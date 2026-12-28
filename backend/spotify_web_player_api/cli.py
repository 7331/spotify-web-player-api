from pathlib import Path
from typing import Annotated, Final

import typer

from spotify_web_player_api.catalogue.cli import catalogue_command_line
from spotify_web_player_api.command import SpotifyCommand
from spotify_web_player_api.library.cli import library_command_line
from spotify_web_player_api.player.cli import player_command_line
from spotify_web_player_api.playlists.cli import playlists_command_line

command_line: Final = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    help="Search Spotify, change your library and playlists, and control your devices. Answers are JSON on stdout.",
)
command_line.add_typer(catalogue_command_line)
command_line.add_typer(library_command_line)
command_line.add_typer(playlists_command_line)
command_line.add_typer(player_command_line)


@command_line.callback()
def choose_account(
    context: typer.Context,
    *,
    session_cookie_file: Annotated[
        Path | None,
        typer.Option(exists=True, dir_okay=False, help="A file holding the sp_dc cookie of a signed-in account"),
    ] = None,
) -> None:
    context.ensure_object(SpotifyCommand).session_cookie_file = session_cookie_file
