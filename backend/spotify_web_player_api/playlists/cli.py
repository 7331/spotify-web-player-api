from typing import Annotated, Final

import typer

from spotify_web_player_api.command import SpotifyCommand
lazy from spotify_web_player_api.playlists.service import PlaylistService

playlists_command_line: Final = typer.Typer(no_args_is_help=True, add_completion=False)


@playlists_command_line.command("playlist-create")
def run_playlist_create_command(context: typer.Context, name: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlaylistService(spotify_client=spotify_client).create_playlist(name)
    )


@playlists_command_line.command("playlist-update")
def run_playlist_update_command(
    context: typer.Context,
    reference: Annotated[str, typer.Argument()],
    name: Annotated[str | None, typer.Option()] = None,
    description: Annotated[str | None, typer.Option()] = None,
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlaylistService(spotify_client=spotify_client).update_playlist(
            reference, name=name, description=description
        )
    )


@playlists_command_line.command("playlist-add")
def run_playlist_add_command(
    context: typer.Context,
    reference: Annotated[str, typer.Argument()],
    track_references: Annotated[list[str], typer.Argument()],
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlaylistService(spotify_client=spotify_client).add_tracks(
            reference, track_references=track_references
        )
    )


@playlists_command_line.command("playlist-remove")
def run_playlist_remove_command(
    context: typer.Context,
    reference: Annotated[str, typer.Argument()],
    uids: Annotated[list[str], typer.Argument()],
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlaylistService(spotify_client=spotify_client).remove_items(reference, uids=uids)
    )


@playlists_command_line.command("playlist-delete")
def run_playlist_delete_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlaylistService(spotify_client=spotify_client).delete_playlist(reference)
    )
