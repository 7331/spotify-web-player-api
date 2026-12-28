from collections.abc import Awaitable, Callable
from pathlib import Path

import typer
lazy import httpx
lazy from pydantic import SecretStr
lazy from pydantic_core import to_json
lazy import uvloop
lazy from websockets.exceptions import WebSocketException

lazy from spotify_web_player_api.client import SpotifyClient, open_httpx_client


class SpotifyCommand:
    """Runs one command: connects, asks Spotify and prints the answer as JSON, or the error in red."""

    def __init__(self) -> None:
        self.session_cookie_file: Path | None = None

    async def call[ResultT](
        self, operation: Callable[[SpotifyClient], Awaitable[ResultT]], *, session_cookie: SecretStr | None
    ) -> ResultT:
        async with open_httpx_client() as httpx_client:
            return await operation(SpotifyClient(httpx_client=httpx_client, session_cookie=session_cookie))

    def print_result[ResultT](self, operation: Callable[[SpotifyClient], Awaitable[ResultT]]) -> None:
        try:
            session_cookie = (
                SecretStr(self.session_cookie_file.read_text().strip()) if self.session_cookie_file else None
            )
            result = uvloop.run(self.call(operation, session_cookie=session_cookie))
        except (httpx.HTTPError, WebSocketException, OSError, ValueError, LookupError, RuntimeError) as error:
            typer.secho(f"{type(error).__name__}: {error}", err=True, fg=typer.colors.RED)
            raise typer.Exit(code=1) from error
        typer.echo(to_json(result, by_alias=False, indent=2))
