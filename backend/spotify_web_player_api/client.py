from collections.abc import Sequence
import re
from typing import Final

import httpx
from pydantic import AliasPath, JsonValue, SecretStr, TypeAdapter
from pydantic_core import from_json

from spotify_web_player_api.authentication import WebPlayerAuthenticator
from spotify_web_player_api.enums import SpotifyResourceKind
from spotify_web_player_api.models import Page

BARE_IDENTIFIER: Final = re.compile(r"[0-9A-Za-z]{22}")
KIND_AND_IDENTIFIER: Final = re.compile(r"(?:^|[:/])(?P<kind>[a-z]+)[:/](?P<identifier>[0-9A-Za-z]{22})(?:[/?#]|$)")


def open_httpx_client(*, language: str = "en", timeout_seconds: float = 30) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.AsyncHTTPTransport(http2=True),
        headers={
            "user-agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
            ),
            "accept-language": language,
        },
        timeout=timeout_seconds,
        follow_redirects=True,
    )


class SpotifyClient:
    """Sends Spotify what its own web player sends, and signs in first when it has to."""

    def __init__(self, *, httpx_client: httpx.AsyncClient, session_cookie: SecretStr | None = None) -> None:
        self.httpx_client = httpx_client
        self.authenticator = WebPlayerAuthenticator(httpx_client=httpx_client, session_cookie=session_cookie)

    def require_session_cookie(self) -> None:
        if self.authenticator.session_cookie is None:
            raise PermissionError("This needs the session cookie of a signed-in account")

    def resolve_uri(self, reference: str, *, kinds: Sequence[SpotifyResourceKind]) -> str:
        """Takes a share link, a URI or a bare identifier. A bare identifier counts as the first kind."""
        reference = reference.strip()
        if BARE_IDENTIFIER.fullmatch(reference):
            return f"spotify:{kinds[0]}:{reference}"
        if (match := KIND_AND_IDENTIFIER.search(reference)) is None or match["kind"] not in kinds:
            raise ValueError(f"Not a Spotify {' or '.join(kinds)} link, URI or identifier")
        return f"spotify:{match['kind']}:{match['identifier']}"

    async def send(
        self,
        *,
        method: str,
        url: str,
        body: dict[str, JsonValue] | None = None,
        operation: str | None = None,
        variables: dict[str, JsonValue] | None = None,
        connection_id: str | None = None,
    ) -> httpx.Response:
        """A 401 or 412 means Spotify dropped the session and did nothing yet, so it signs in again and sends once more."""
        for _ in range(2):
            session = await self.authenticator.fetch_session(operation=operation)
            if operation is not None:
                query_hash = session.build.query_hashes[operation]
                body = {
                    "variables": variables,
                    "operationName": operation,
                    "extensions": {"persistedQuery": {"version": 1, "sha256Hash": query_hash}},
                }
            response = await self.authenticator.send(
                self.httpx_client.build_request(
                    method,
                    url,
                    json=body,
                    headers={
                        "authorization": f"Bearer {session.access_token.get_secret_value()}",
                        "client-token": session.client_token.get_secret_value(),
                        "spotify-app-version": session.build.client_version,
                        "app-platform": "WebPlayer",
                        "accept": "application/json",
                        "content-type": "application/json;charset=UTF-8",
                        **({"x-spotify-connection-id": connection_id} if connection_id else {}),
                    },
                )
            )
            if response.status_code not in {401, 412}:
                break
            await self.authenticator.forget_session(session)
        self.authenticator.raise_for_status(response)
        return response

    async def send_query[ValueT](
        self, operation: str, *, variables: dict[str, JsonValue], path: AliasPath, value_type: TypeAdapter[ValueT]
    ) -> ValueT:
        """Sends one of the web player's own queries and reads the part of the reply that `path` points at."""
        response = await self.send(
            method="POST",
            url="https://api-partner.spotify.com/pathfinder/v2/query",
            operation=operation,
            variables=variables,
        )
        if (data := from_json(response.content).get("data")) is None:
            raise RuntimeError("Spotify answered the query without data")
        if AliasPath(str(path.path[0]), "__typename").search_dict_for_path(data) == "NotFound":
            raise LookupError("Spotify has nothing with this URI")
        return value_type.validate_python(path.search_dict_for_path(data))

    async def fetch_pages[ItemT](
        self,
        operation: str,
        *,
        variables: dict[str, JsonValue],
        path: AliasPath,
        page_type: TypeAdapter[Page[ItemT]],
        maximum_count: int | None = None,
    ) -> list[ItemT]:
        """Reads every page, or the first `maximum_count` items. A list that ends early raises, so none looks complete."""
        if maximum_count is not None and maximum_count < 1:
            raise ValueError("maximum_count must be positive")
        items: list[ItemT] = []
        while True:
            page = await self.send_query(
                operation, variables={**variables, "offset": len(items)}, path=path, value_type=page_type
            )
            if page.total_count < 0:
                raise ValueError("Spotify returned a negative item total")
            items.extend(page.items)
            wanted_count = page.total_count if maximum_count is None else min(maximum_count, page.total_count)
            if len(items) >= wanted_count:
                return items[:wanted_count]
            if not page.items:
                raise RuntimeError(f"Spotify stopped at {len(items)} of {page.total_count} items")
