from typing import Annotated

from pydantic import TypeAdapter
import typer

from spotify_web_player_api.infrastructure.spotify_api.schemas import LibraryPlaylist, LikedTrackEntry, UserReference
from spotify_web_player_api.lifespan.command import render_use_case

library_command_line = typer.Typer(no_args_is_help=True, add_completion=False)


@library_command_line.command("profile")
def render_profile(context: typer.Context) -> None:
    render_use_case(
        context, use_case=lambda spotify: spotify.library.get_profile(), result_adapter=TypeAdapter(UserReference)
    )


@library_command_line.command("my-playlists")
def render_playlists(context: typer.Context) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.library.list_playlists(),
        result_adapter=TypeAdapter(list[LibraryPlaylist]),
    )


@library_command_line.command("liked-tracks")
def render_liked_tracks(
    context: typer.Context, maximum_count: Annotated[int | None, typer.Option(min=1)] = None
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.library.list_liked_tracks(maximum_count=maximum_count),
        result_adapter=TypeAdapter(list[LikedTrackEntry]),
    )


@library_command_line.command("is-liked")
def render_liked_state(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.library.has_liked_track(reference),
        result_adapter=TypeAdapter(bool),
    )


@library_command_line.command("like")
def run_like(context: typer.Context, references: Annotated[list[str], typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.library.add_liked_tracks(references),
        result_adapter=TypeAdapter(None),
    )


@library_command_line.command("unlike")
def run_unlike(context: typer.Context, references: Annotated[list[str], typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.library.remove_liked_tracks(references),
        result_adapter=TypeAdapter(None),
    )
