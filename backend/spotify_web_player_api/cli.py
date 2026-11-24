import typer

from spotify_web_player_api.spotify.catalogue.cli import catalogue_command_line

command_line = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Spotify web player API client: frozen pydantic models and a Typer CLI, no login for public data",
)
command_line.add_typer(catalogue_command_line)


def run_command_line() -> None:
    command_line()
