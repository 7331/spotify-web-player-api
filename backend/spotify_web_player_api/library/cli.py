from typing import Annotated, Final

import typer

from spotify_web_player_api.command import SpotifyCommand
lazy from spotify_web_player_api.library.service import LibraryService

library_command_line: Final = typer.Typer(no_args_is_help=True, add_completion=False)


@library_command_line.command("profile")
def run_profile_command(context: typer.Context) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: LibraryService(spotify_client=spotify_client).fetch_profile()
    )


@library_command_line.command("my-playlists")
def run_my_playlists_command(context: typer.Context) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: LibraryService(spotify_client=spotify_client).fetch_playlists()
    )


@library_command_line.command("liked-tracks")
def run_liked_tracks_command(
    context: typer.Context, maximum_count: Annotated[int | None, typer.Option(min=1)] = None
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: LibraryService(spotify_client=spotify_client).fetch_liked_tracks(
            maximum_count=maximum_count
        )
    )


@library_command_line.command("is-liked")
def run_is_liked_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: LibraryService(spotify_client=spotify_client).has_liked_track(reference)
    )


@library_command_line.command("like")
def run_like_command(context: typer.Context, references: Annotated[list[str], typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: LibraryService(spotify_client=spotify_client).add_liked_tracks(references)
    )


@library_command_line.command("unlike")
def run_unlike_command(context: typer.Context, references: Annotated[list[str], typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: LibraryService(spotify_client=spotify_client).remove_liked_tracks(references)
    )
