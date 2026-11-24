from typing import Annotated

from pydantic import TypeAdapter
import typer

from spotify_web_player_api.lifespan.command import render_use_case

playlists_command_line = typer.Typer(no_args_is_help=True, add_completion=False)


@playlists_command_line.command("playlist-create")
def render_created_playlist_uri(context: typer.Context, name: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.playlists.create_playlist(name),
        result_adapter=TypeAdapter(str),
    )


@playlists_command_line.command("playlist-update")
def run_playlist_update(
    context: typer.Context,
    reference: Annotated[str, typer.Argument()],
    name: Annotated[str | None, typer.Option()] = None,
    description: Annotated[str | None, typer.Option()] = None,
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.playlists.update_playlist(reference, name=name, description=description),
        result_adapter=TypeAdapter(None),
    )


@playlists_command_line.command("playlist-add")
def run_playlist_addition(
    context: typer.Context,
    reference: Annotated[str, typer.Argument()],
    track_references: Annotated[list[str], typer.Argument()],
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.playlists.add_tracks(reference, track_references=track_references),
        result_adapter=TypeAdapter(None),
    )


@playlists_command_line.command("playlist-remove")
def run_playlist_removal(
    context: typer.Context,
    reference: Annotated[str, typer.Argument()],
    uids: Annotated[list[str], typer.Argument()],
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.playlists.remove_items(reference, uids=uids),
        result_adapter=TypeAdapter(None),
    )


@playlists_command_line.command("playlist-delete")
def run_playlist_deletion(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.playlists.delete_playlist(reference),
        result_adapter=TypeAdapter(None),
    )
