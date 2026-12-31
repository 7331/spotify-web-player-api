from datetime import UTC, datetime, timedelta
from typing import override
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import httpx
from pydantic import JsonValue, SecretStr
from pydantic_core import from_json, to_json

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.models import WebPlayerBuild, WebPlayerSession


class OfflineTestCase(IsolatedAsyncioTestCase):
    """A client that is already signed in and gets made-up replies, so no test needs the network or an account."""

    @override
    async def asyncSetUp(self) -> None:
        self.answer = AsyncMock()
        httpx_client = httpx.AsyncClient(transport=httpx.MockTransport(self.answer))
        self.addAsyncCleanup(httpx_client.aclose)
        self.client = SpotifyClient(httpx_client=httpx_client, session_cookie=SecretStr("made-up-cookie"))

    def queue_replies(self, *replies: object, operation: str = "") -> None:
        """Signs in with a player that knows this one query, and answers the next requests in this order."""
        self.client.authenticator.session = WebPlayerSession(
            build=WebPlayerBuild(
                client_version="1.2",
                one_time_password_secret=SecretStr("made-up-secret"),
                one_time_password_version=1,
                query_hashes={operation: "made-up-hash"},
                chunk_urls=[],
            ),
            access_token=SecretStr("made-up-access"),
            client_token=SecretStr("made-up-client"),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        self.answer.reset_mock()
        self.answer.side_effect = [httpx.Response(200, content=to_json(reply)) for reply in replies]

    def list_requests(self) -> list[httpx.Request]:
        return [call.args[0] for call in self.answer.await_args_list]

    def read_variables(self) -> dict[str, JsonValue]:
        """What the only query sent so far asked for."""
        [request] = self.list_requests()
        return from_json(request.content)["variables"]
