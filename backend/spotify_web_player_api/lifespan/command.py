from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr, TypeAdapter
import typer
import uvloop

from spotify_web_player_api.infrastructure.spotify_api.errors import SpotifyApiError
from spotify_web_player_api.lifespan.composition import open_spotify_services
from spotify_web_player_api.lifespan.resources import SpotifyServices
from spotify_web_player_api.spotify.catalogue.errors import CatalogueError
from spotify_web_player_api.spotify.player.errors import PlayerError


class CommandLineOptions(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_cookie_file: Path | None


def read_session_cookie(context: typer.Context) -> SecretStr | None:
    options = context.find_object(CommandLineOptions)
    if options is None or options.session_cookie_file is None:
        return None
    return SecretStr(options.session_cookie_file.read_text().strip())


async def run_use_case[ResultT](
    use_case: Callable[[SpotifyServices], Awaitable[ResultT]], *, session_cookie: SecretStr | None
) -> ResultT:
    async with open_spotify_services(session_cookie=session_cookie) as spotify:
        return await use_case(spotify)


def render_use_case[ResultT](
    context: typer.Context,
    *,
    use_case: Callable[[SpotifyServices], Awaitable[ResultT]],
    result_adapter: TypeAdapter[ResultT],
) -> None:
    try:
        result = uvloop.run(run_use_case(use_case, session_cookie=read_session_cookie(context)))
    except (SpotifyApiError, CatalogueError, PlayerError, httpx.TransportError) as error:
        typer.secho(f"{type(error).__name__}: {error}", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1) from error
    typer.echo(result_adapter.dump_json(result, indent=2).decode())
