import asyncio
import base64
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
import hmac
import re
from typing import Final
import uuid

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr

from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    AccessTokenResponse,
    ApplicationServerConfigurationResponse,
    ClientTokenDataRequest,
    ClientTokenDeviceRequest,
    ClientTokenRequest,
    ClientTokenResponse,
    SpotifyApiLoginError,
    SpotifyApiOperation,
    SpotifyApiStatusError,
    SpotifyApiWebPlayerError,
    parse_response,
    require_successful_response,
)

WEB_PLAYER_URL: Final[str] = "https://open.spotify.com/"
ACCESS_TOKEN_URL: Final[str] = "https://open.spotify.com/api/token"  # noqa: S105  # a URL, not a secret
CLIENT_TOKEN_URL: Final[str] = "https://clienttoken.spotify.com/v1/clienttoken"  # noqa: S105  # a URL, not a secret
SCRIPT_URL_PREFIX: Final[str] = "https://open.spotifycdn.com/cdn/build/web-player/"
APPLICATION_SERVER_CONFIGURATION: Final[re.Pattern[str]] = re.compile(
    r'<script id="appServerConfig" type="text/plain">([^<]+)</script>'
)
MAIN_SCRIPT_URL: Final[re.Pattern[str]] = re.compile(
    r'"(https://open\.spotifycdn\.com/cdn/build/web-player/web-player\.[0-9a-f]+\.js)"'
)
ONE_TIME_PASSWORD_SECRET: Final[re.Pattern[str]] = re.compile(
    r'secret\s*:\s*(["\'])(?P<secret>.*?)\1\s*,?\s*version\s*:\s*(?P<version>\d+)', re.DOTALL
)
QUERY_HASH: Final[re.Pattern[str]] = re.compile(r'"(?P<operation>[^"]+)",\s*"(?:query|mutation)",\s*"(?P<hash>[^"]+)"')
CHUNK_LOADER: Final[re.Pattern[str]] = re.compile(
    r'\.u=[\w$]+=>""\+\(\((?P<names>\{[^{}]*\})\)\[[\w$]+\]\|\|[\w$]+\)\+"\."\+\((?P<hashes>\{[^{}]*\})\)\[[\w$]+\]\+"\.js"'
)
CHUNK_MAP_ENTRY: Final[re.Pattern[str]] = re.compile(r'(\d+):"([^"]+)"')
CHUNK_DOWNLOAD_CONCURRENCY: Final[int] = 8
CREDENTIALS_EXPIRY_MARGIN: Final[timedelta] = timedelta(seconds=60)
ONE_TIME_PASSWORD_PERIOD_SECONDS: Final[int] = 30
REJECTED_SESSION_STATUS_CODES: Final[frozenset[int]] = frozenset(
    {httpx.codes.UNAUTHORIZED, httpx.codes.PRECONDITION_FAILED}
)


class WebPlayerBuild(BaseModel):
    model_config = ConfigDict(frozen=True)

    client_version: str
    one_time_password_secret: SecretStr
    one_time_password_version: int
    query_hashes: dict[str, str]
    chunk_urls: tuple[str, ...]


class WebPlayerCredentials(BaseModel):
    model_config = ConfigDict(frozen=True)

    access_token: SecretStr
    client_token: SecretStr
    expires_at: datetime


class WebPlayerSession(BaseModel):
    model_config = ConfigDict(frozen=True)

    build: WebPlayerBuild
    credentials: WebPlayerCredentials

    def build_authorization_headers(self) -> dict[str, str]:
        return {
            "authorization": f"Bearer {self.credentials.access_token.get_secret_value()}",
            "client-token": self.credentials.client_token.get_secret_value(),
            "spotify-app-version": self.build.client_version,
            "app-platform": "WebPlayer",
            "accept": "application/json",
            "content-type": "application/json;charset=UTF-8",
        }


class WebPlayerAuthenticator:
    def __init__(self, *, http_client: httpx.AsyncClient, session_cookie: SecretStr | None) -> None:
        self.http_client = http_client
        self.session_cookie = session_cookie
        self.lock = asyncio.Lock()
        self.session: WebPlayerSession | None = None

    @staticmethod
    def generate_one_time_password(secret: SecretStr, *, moment: datetime) -> str:
        key = "".join(
            str(ord(character) ^ (index % 33 + 9)) for index, character in enumerate(secret.get_secret_value())
        ).encode("ascii")
        counter = int(moment.timestamp()) // ONE_TIME_PASSWORD_PERIOD_SECONDS
        digest = hmac.digest(key, counter.to_bytes(8, "big"), "sha1")
        offset = digest[-1] & 0x0F
        code = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
        return f"{code % 1_000_000:06d}"

    @staticmethod
    def list_chunk_urls(script: str) -> list[str]:
        if (loader := CHUNK_LOADER.search(script)) is None:
            raise SpotifyApiWebPlayerError("The web player script no longer carries its chunk loader")
        chunk_names = dict(CHUNK_MAP_ENTRY.findall(loader["names"]))
        return [
            f"{SCRIPT_URL_PREFIX}{chunk_names.get(chunk_number, chunk_number)}.{chunk_hash}.js"
            for chunk_number, chunk_hash in CHUNK_MAP_ENTRY.findall(loader["hashes"])
        ]

    async def load_build(self) -> WebPlayerBuild:
        page = await self.http_client.get(WEB_PLAYER_URL)
        require_successful_response(page)
        if (configuration_match := APPLICATION_SERVER_CONFIGURATION.search(page.text)) is None:
            raise SpotifyApiWebPlayerError("The web player page no longer carries its configuration")
        if (script_url_match := MAIN_SCRIPT_URL.search(page.text)) is None:
            raise SpotifyApiWebPlayerError("The web player page no longer names its main script")
        try:
            configuration = ApplicationServerConfigurationResponse.model_validate_json(
                base64.b64decode(configuration_match[1])
            )
        except ValueError as error:
            raise SpotifyApiWebPlayerError(
                "The web player configuration no longer matches the expected shape"
            ) from error
        script_response = await self.http_client.get(script_url_match[1])
        require_successful_response(script_response)
        script = script_response.text
        newest_secret = max(
            ONE_TIME_PASSWORD_SECRET.finditer(script),
            key=lambda secret_match: int(secret_match["version"]),
            default=None,
        )
        if newest_secret is None:
            raise SpotifyApiWebPlayerError("The web player script no longer carries a one-time password secret")
        return WebPlayerBuild(
            client_version=configuration.client_version,
            one_time_password_secret=SecretStr(newest_secret["secret"]),
            one_time_password_version=int(newest_secret["version"]),
            query_hashes={query["operation"]: query["hash"] for query in QUERY_HASH.finditer(script)},
            chunk_urls=tuple(self.list_chunk_urls(script)),
        )

    async def load_complete_build(self, build: WebPlayerBuild) -> WebPlayerBuild:
        query_hashes: dict[str, str] = {}
        download_slots = asyncio.Semaphore(CHUNK_DOWNLOAD_CONCURRENCY)

        async def collect_chunk_query_hashes(chunk_url: str) -> None:
            async with download_slots:
                chunk = await self.http_client.get(chunk_url)
            require_successful_response(chunk)
            query_hashes.update({query["operation"]: query["hash"] for query in QUERY_HASH.finditer(chunk.text)})

        async with asyncio.TaskGroup() as downloads:
            for chunk_url in build.chunk_urls:
                downloads.create_task(collect_chunk_query_hashes(chunk_url))
        return WebPlayerBuild(
            client_version=build.client_version,
            one_time_password_secret=build.one_time_password_secret,
            one_time_password_version=build.one_time_password_version,
            query_hashes=query_hashes | build.query_hashes,
            chunk_urls=(),
        )

    async def create_credentials(self, build: WebPlayerBuild) -> WebPlayerCredentials:
        one_time_password = self.generate_one_time_password(build.one_time_password_secret, moment=datetime.now(UTC))
        access_token = parse_response(
            await self.http_client.get(
                ACCESS_TOKEN_URL,
                params={
                    "reason": "init",
                    "productType": "web-player",
                    "totp": one_time_password,
                    "totpServer": one_time_password,
                    "totpVer": str(build.one_time_password_version),
                },
                headers=(
                    {} if self.session_cookie is None else {"cookie": f"sp_dc={self.session_cookie.get_secret_value()}"}
                ),
            ),
            model=AccessTokenResponse,
        )
        if self.session_cookie is not None and access_token.is_anonymous:
            raise SpotifyApiLoginError("Spotify did not accept the session cookie")
        client_token = parse_response(
            await self.http_client.post(
                CLIENT_TOKEN_URL,
                content=ClientTokenRequest(
                    client_data=ClientTokenDataRequest(
                        client_version=build.client_version,
                        client_id=access_token.client_id,
                        js_sdk_data=ClientTokenDeviceRequest(device_id=str(uuid.uuid4())),
                    )
                ).model_dump_json(),
                headers={"accept": "application/json", "content-type": "application/json"},
            ),
            model=ClientTokenResponse,
        )
        return WebPlayerCredentials(
            access_token=access_token.access_token,
            client_token=client_token.granted_token.token,
            expires_at=access_token.expires_at,
        )

    async def open_session(self, known_build: WebPlayerBuild | None) -> WebPlayerSession:
        if known_build is not None:
            with suppress(SpotifyApiStatusError):
                return WebPlayerSession(build=known_build, credentials=await self.create_credentials(known_build))
        build = await self.load_build()
        return WebPlayerSession(build=build, credentials=await self.create_credentials(build))

    async def get_session(self, *, operation: SpotifyApiOperation | None, needs_login: bool) -> WebPlayerSession:
        if needs_login and self.session_cookie is None:
            raise SpotifyApiLoginError("This call needs a session cookie")
        async with self.lock:
            session = self.session
            if session is None or session.credentials.expires_at - datetime.now(UTC) < CREDENTIALS_EXPIRY_MARGIN:
                session = await self.open_session(None if session is None else session.build)
            if operation is not None and operation not in session.build.query_hashes and session.build.chunk_urls:
                session = WebPlayerSession(
                    build=await self.load_complete_build(session.build), credentials=session.credentials
                )
            self.session = session
            return session

    async def forget_session(self, rejected_session: WebPlayerSession) -> None:
        async with self.lock:
            if self.session is rejected_session:
                self.session = None

    async def send_authorized(
        self,
        send: Callable[[WebPlayerSession], Awaitable[httpx.Response]],
        *,
        operation: SpotifyApiOperation | None,
        needs_login: bool,
    ) -> httpx.Response:
        session = await self.get_session(operation=operation, needs_login=needs_login)
        response = await send(session)
        if response.status_code in REJECTED_SESSION_STATUS_CODES:
            await self.forget_session(session)
            session = await self.get_session(operation=operation, needs_login=needs_login)
            response = await send(session)
        return response
