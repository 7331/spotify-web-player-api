import asyncio
import base64
from contextlib import suppress
from datetime import UTC, datetime, timedelta
import hmac
import re
from typing import Final
import uuid

import httpx
from pydantic import AliasPath, SecretStr, TypeAdapter
from pydantic_core import from_json

from spotify_web_player_api.models import WebPlayerBuild, WebPlayerSession

SERVER_CONFIGURATION: Final = re.compile(r'<script id="appServerConfig" type="text/plain">([^<]+)</script>')
MAIN_SCRIPT_URL: Final = re.compile(r'"(https://open\.spotifycdn\.com/cdn/build/web-player/web-player\.[0-9a-f]+\.js)"')
ONE_TIME_PASSWORD_SECRET: Final = re.compile(
    r'secret\s*:\s*(["\'])(?P<secret>.*?)\1\s*,?\s*version\s*:\s*(?P<version>\d+)', re.DOTALL
)
QUERY_HASH: Final = re.compile(r'"([^"]+)",\s*"(?:query|mutation)",\s*"([^"]+)"')
CHUNK_LOADER: Final = re.compile(
    r'\.u=[\w$]+=>""\+\(\((?P<names>\{[^{}]*\})\)\[[\w$]+\]\|\|[\w$]+\)\+"\."\+\((?P<hashes>\{[^{}]*\})\)\[[\w$]+\]\+"\.js"'
)
CHUNK_MAP_ENTRY: Final = re.compile(r'(\d+):"([^"]+)"')
COOKIE_VALUE: Final = re.compile(r"[!-~]*")


class WebPlayerAuthenticator:
    """Signs in the way Spotify's own web player does, with your cookie or without an account.

    The session stays in memory only. The cookie goes to Spotify's token address and nowhere else.
    """

    def __init__(self, *, httpx_client: httpx.AsyncClient, session_cookie: SecretStr | None) -> None:
        # HTTPX puts a header it can't send in its error, so a cookie with a line break in it would show up there.
        if session_cookie is not None and COOKIE_VALUE.fullmatch(session_cookie.get_secret_value()) is None:
            raise ValueError("The session cookie has a space, a line break or another character no cookie can have")
        self.httpx_client = httpx_client
        self.session_cookie = session_cookie
        self.lock = asyncio.Lock()
        self.session: WebPlayerSession | None = None

    async def send(self, request: httpx.Request) -> httpx.Response:
        """Raises HTTPX's own errors, but on a copy of the request without the tokens, the cookie or the password."""
        bare_request = httpx.Request(request.method, request.url.copy_with(query=None))
        try:
            return await self.httpx_client.send(request)
        except httpx.RequestError as error:
            error.request = bare_request
            raise

    def raise_for_status(self, response: httpx.Response) -> None:
        """Raises HTTPX's own error with only the address, the status and how long Spotify asks you to wait."""
        httpx.Response(
            response.status_code,
            headers={name: value for name, value in response.headers.items() if name == "retry-after"},
            request=httpx.Request(response.request.method, response.url.copy_with(query=None)),
        ).raise_for_status()

    async def download(self, url: str) -> str:
        response = await self.send(self.httpx_client.build_request("GET", url))
        self.raise_for_status(response)
        return response.text

    async def load_build(self) -> WebPlayerBuild:
        page = await self.download("https://open.spotify.com/")
        configuration = SERVER_CONFIGURATION.search(page)
        script_url = MAIN_SCRIPT_URL.search(page)
        if configuration is None or script_url is None:
            raise RuntimeError("The web player page no longer carries its configuration and main script")
        script = await self.download(script_url[1])
        secrets = {int(match["version"]): match["secret"] for match in ONE_TIME_PASSWORD_SECRET.finditer(script)}
        if (chunk_loader := CHUNK_LOADER.search(script)) is None or not secrets:
            raise RuntimeError("The web player script no longer carries its chunk list and one-time password secret")
        newest_version = max(secrets)
        chunk_names = dict(CHUNK_MAP_ENTRY.findall(chunk_loader["names"]))
        return WebPlayerBuild(
            client_version=from_json(base64.b64decode(configuration[1])).get("clientVersion"),
            one_time_password_secret=SecretStr(secrets[newest_version]),
            one_time_password_version=newest_version,
            query_hashes=dict(QUERY_HASH.findall(script)),
            chunk_urls=[
                f"https://open.spotifycdn.com/cdn/build/web-player/{chunk_names.get(number, number)}.{chunk_hash}.js"
                for number, chunk_hash in CHUNK_MAP_ENTRY.findall(chunk_loader["hashes"])
            ],
        )

    async def load_remaining_query_hashes(self, build: WebPlayerBuild) -> None:
        """Search and credits live in the player's other script files, so those are read once, eight at a time."""
        chunk_hashes: dict[str, str] = {}
        download_slots = asyncio.Semaphore(8)

        async def read_chunk(chunk_url: str) -> None:
            async with download_slots:
                chunk_hashes.update(QUERY_HASH.findall(await self.download(chunk_url)))

        try:
            async with asyncio.TaskGroup() as downloads:
                for chunk_url in build.chunk_urls:
                    downloads.create_task(read_chunk(chunk_url))
        except ExceptionGroup as failures:
            raise failures.exceptions[0] from None
        build.query_hashes = {**chunk_hashes, **build.query_hashes}
        build.chunk_urls = []

    def generate_one_time_password(self, secret: SecretStr) -> str:
        key = "".join(
            str(ord(character) ^ (index % 33 + 9)) for index, character in enumerate(secret.get_secret_value())
        ).encode("ascii")
        period = int(datetime.now(UTC).timestamp()) // 30
        digest = hmac.digest(key, period.to_bytes(8, "big"), "sha1")
        offset = digest[-1] & 0x0F
        code = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
        return f"{code % 1_000_000:06d}"

    async def sign_in(self, build: WebPlayerBuild) -> WebPlayerSession:
        """A missing token fails in WebPlayerSession, whose error names the field and never shows the other token."""
        one_time_password = self.generate_one_time_password(build.one_time_password_secret)
        access_response = await self.send(
            self.httpx_client.build_request(
                "GET",
                "https://open.spotify.com/api/token",
                params={
                    "reason": "init",
                    "productType": "web-player",
                    "totp": one_time_password,
                    "totpServer": one_time_password,
                    "totpVer": str(build.one_time_password_version),
                },
                headers={"cookie": f"sp_dc={self.session_cookie.get_secret_value()}"} if self.session_cookie else {},
            )
        )
        self.raise_for_status(access_response)
        access_reply = from_json(access_response.content)
        if self.session_cookie is not None and access_reply.get("isAnonymous") is not False:
            raise PermissionError("Spotify did not accept the session cookie")
        client_response = await self.send(
            self.httpx_client.build_request(
                "POST",
                "https://clienttoken.spotify.com/v1/clienttoken",
                json={
                    "client_data": {
                        "client_version": build.client_version,
                        "client_id": TypeAdapter(str).validate_python(access_reply.get("clientId")),
                        "js_sdk_data": {
                            "device_brand": "unknown",
                            "device_model": "unknown",
                            "os": "linux",
                            "os_version": "unknown",
                            "device_id": str(uuid.uuid4()),
                            "device_type": "computer",
                        },
                    }
                },
                headers={"accept": "application/json"},
            )
        )
        self.raise_for_status(client_response)
        return WebPlayerSession(
            build=build,
            access_token=access_reply.get("accessToken"),
            client_token=AliasPath("granted_token", "token").search_dict_for_path(from_json(client_response.content)),
            expires_at=access_reply.get("accessTokenExpirationTimestampMs"),
        )

    async def open_session(self) -> WebPlayerSession:
        if self.session is not None:
            # Spotify changes the password secret now and then. The web player is loaded again when it did.
            with suppress(httpx.HTTPStatusError):
                return await self.sign_in(self.session.build)
        return await self.sign_in(await self.load_build())

    async def fetch_session(self, *, operation: str | None = None) -> WebPlayerSession:
        """Renews the session when it has under a minute left. Calls that arrive together share one sign-in."""
        async with self.lock:
            if self.session is None or self.session.expires_at - datetime.now(UTC) < timedelta(seconds=60):
                self.session = await self.open_session()
            build = self.session.build
            if operation is not None and operation not in build.query_hashes:
                await self.load_remaining_query_hashes(build)
                if operation not in build.query_hashes:
                    raise RuntimeError(f"The web player no longer has the query {operation}")
            return self.session

    async def forget_session(self, stale_session: WebPlayerSession) -> None:
        async with self.lock:
            if self.session is stale_session:
                self.session = None
