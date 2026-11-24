import asyncio
import base64
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
import hmac
import re
import uuid

import httpx
from pydantic import SecretStr

from spotify_web_player_api.infrastructure.spotify_api.enums import SpotifyApiOperation
from spotify_web_player_api.infrastructure.spotify_api.errors import (
    SpotifyApiLoginError,
    SpotifyApiStatusError,
    SpotifyApiWebPlayerError,
)
from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    AccessTokenResponse,
    ApplicationServerConfigurationResponse,
    ClientTokenDataRequest,
    ClientTokenDeviceRequest,
    ClientTokenRequest,
    ClientTokenResponse,
    parse_response,
    require_successful_response,
)
from spotify_web_player_api.infrastructure.spotify_api.types import (
    WebPlayerBuild,
    WebPlayerCredentials,
    WebPlayerSession,
)

SCRIPT_URL_PREFIX = "https://open.spotifycdn.com/cdn/build/web-player/"
APPLICATION_SERVER_CONFIGURATION = re.compile(r'<script id="appServerConfig" type="text/plain">([^<]+)</script>')
MAIN_SCRIPT_URL = re.compile(r'"(https://open\.spotifycdn\.com/cdn/build/web-player/web-player\.[0-9a-f]+\.js)"')
ONE_TIME_PASSWORD_SECRET = re.compile(
    r'secret\s*:\s*(["\'])(?P<secret>.*?)\1\s*,?\s*version\s*:\s*(?P<version>\d+)', re.DOTALL
)
QUERY_HASH = re.compile(r'"(?P<operation>[^"]+)",\s*"(?:query|mutation)",\s*"(?P<hash>[^"]+)"')
CHUNK_LOADER = re.compile(
    r'\.u=[\w$]+=>""\+\(\((?P<names>\{[^{}]*\})\)\[[\w$]+\]\|\|[\w$]+\)\+"\."\+\((?P<hashes>\{[^{}]*\})\)\[[\w$]+\]\+"\.js"'
)
CHUNK_MAP_ENTRY = re.compile(r'(\d+):"([^"]+)"')
CREDENTIALS_EXPIRY_MARGIN = timedelta(seconds=60)
ONE_TIME_PASSWORD_PERIOD_SECONDS = 30
REJECTED_SESSION_STATUS_CODES = frozenset({httpx.codes.UNAUTHORIZED, httpx.codes.PRECONDITION_FAILED})


def generate_one_time_password(secret: SecretStr, *, moment: datetime) -> str:
    key = "".join(
        str(ord(character) ^ (index % 33 + 9)) for index, character in enumerate(secret.get_secret_value())
    ).encode("ascii")
    counter = int(moment.timestamp()) // ONE_TIME_PASSWORD_PERIOD_SECONDS
    digest = hmac.digest(key, counter.to_bytes(8, "big"), "sha1")
    offset = digest[-1] & 0x0F
    code = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
    return f"{code % 1_000_000:06d}"


def list_chunk_urls(script: str) -> list[str]:
    if (loader := CHUNK_LOADER.search(script)) is None:
        raise SpotifyApiWebPlayerError("The web player script no longer carries its chunk loader")
    chunk_names = dict(CHUNK_MAP_ENTRY.findall(loader["names"]))
    return [
        f"{SCRIPT_URL_PREFIX}{chunk_names.get(chunk_number, chunk_number)}.{chunk_hash}.js"
        for chunk_number, chunk_hash in CHUNK_MAP_ENTRY.findall(loader["hashes"])
    ]


async def load_web_player_build(http: httpx.AsyncClient) -> WebPlayerBuild:
    page = await http.get("https://open.spotify.com/")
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
        raise SpotifyApiWebPlayerError("The web player configuration no longer matches the expected shape") from error
    script_response = await http.get(script_url_match[1])
    require_successful_response(script_response)
    script = script_response.text
    newest_secret = max(
        ONE_TIME_PASSWORD_SECRET.finditer(script), key=lambda secret_match: int(secret_match["version"]), default=None
    )
    if newest_secret is None:
        raise SpotifyApiWebPlayerError("The web player script no longer carries a one-time password secret")
    return WebPlayerBuild(
        client_version=configuration.client_version,
        one_time_password_secret=SecretStr(newest_secret["secret"]),
        one_time_password_version=int(newest_secret["version"]),
        query_hashes={query["operation"]: query["hash"] for query in QUERY_HASH.finditer(script)},
        chunk_urls=tuple(list_chunk_urls(script)),
    )


async def load_complete_web_player_build(http: httpx.AsyncClient, *, build: WebPlayerBuild) -> WebPlayerBuild:
    query_hashes: dict[str, str] = {}
    download_slots = asyncio.Semaphore(8)

    async def collect_chunk_query_hashes(chunk_url: str) -> None:
        async with download_slots:
            chunk = await http.get(chunk_url)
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


async def create_web_player_credentials(
    http: httpx.AsyncClient, *, build: WebPlayerBuild, session_cookie: SecretStr | None
) -> WebPlayerCredentials:
    one_time_password = generate_one_time_password(build.one_time_password_secret, moment=datetime.now(UTC))
    access_token = parse_response(
        await http.get(
            "https://open.spotify.com/api/token",
            params={
                "reason": "init",
                "productType": "web-player",
                "totp": one_time_password,
                "totpServer": one_time_password,
                "totpVer": str(build.one_time_password_version),
            },
            headers={} if session_cookie is None else {"cookie": f"sp_dc={session_cookie.get_secret_value()}"},
        ),
        model=AccessTokenResponse,
    )
    if session_cookie is not None and access_token.is_anonymous:
        raise SpotifyApiLoginError("Spotify did not accept the session cookie")
    client_token = parse_response(
        await http.post(
            "https://clienttoken.spotify.com/v1/clienttoken",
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


async def open_web_player_session(
    http: httpx.AsyncClient, *, known_build: WebPlayerBuild | None, session_cookie: SecretStr | None
) -> WebPlayerSession:
    if known_build is not None:
        with suppress(SpotifyApiStatusError):
            return WebPlayerSession(
                build=known_build,
                credentials=await create_web_player_credentials(http, build=known_build, session_cookie=session_cookie),
            )
    build = await load_web_player_build(http)
    return WebPlayerSession(
        build=build,
        credentials=await create_web_player_credentials(http, build=build, session_cookie=session_cookie),
    )


def build_authorization_headers(session: WebPlayerSession) -> dict[str, str]:
    return {
        "authorization": f"Bearer {session.credentials.access_token.get_secret_value()}",
        "client-token": session.credentials.client_token.get_secret_value(),
        "spotify-app-version": session.build.client_version,
        "app-platform": "WebPlayer",
        "accept": "application/json",
        "content-type": "application/json;charset=UTF-8",
    }


class WebPlayerAuthenticator:
    def __init__(self, *, http: httpx.AsyncClient, session_cookie: SecretStr | None) -> None:
        self.http = http
        self.session_cookie = session_cookie
        self.lock = asyncio.Lock()
        self.session: WebPlayerSession | None = None

    async def get_session(self, *, operation: SpotifyApiOperation | None, needs_login: bool) -> WebPlayerSession:
        if needs_login and self.session_cookie is None:
            raise SpotifyApiLoginError("This call needs a session cookie")
        async with self.lock:
            session = self.session
            if session is None or session.credentials.expires_at - datetime.now(UTC) < CREDENTIALS_EXPIRY_MARGIN:
                session = await open_web_player_session(
                    self.http,
                    known_build=None if session is None else session.build,
                    session_cookie=self.session_cookie,
                )
            if operation is not None and operation not in session.build.query_hashes and session.build.chunk_urls:
                session = WebPlayerSession(
                    build=await load_complete_web_player_build(self.http, build=session.build),
                    credentials=session.credentials,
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
