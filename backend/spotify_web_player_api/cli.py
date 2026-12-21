from pathlib import Path
from typing import Annotated, Final

import typer

from spotify_web_player_api.lifespan.command import CommandLineOptions
from spotify_web_player_api.spotify.catalogue.cli import catalogue_command_line
from spotify_web_player_api.spotify.library.cli import library_command_line
from spotify_web_player_api.spotify.player.cli import player_command_line
from spotify_web_player_api.spotify.playlists.cli import playlists_command_line

command_line: Final = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Spotify web player API client: frozen pydantic models and a Typer CLI, no login for public data",
)
command_line.add_typer(catalogue_command_line)
command_line.add_typer(library_command_line)
command_line.add_typer(playlists_command_line)
command_line.add_typer(player_command_line)


@command_line.callback()
def configure_command_line(
    context: typer.Context,
    session_cookie_file: Annotated[
        Path | None,
        typer.Option(exists=True, dir_okay=False, help="A file holding the sp_dc cookie of a signed-in account"),
    ] = None,
) -> None:
    context.obj = CommandLineOptions(session_cookie_file=session_cookie_file)


def run_command_line() -> None:
    command_line()
