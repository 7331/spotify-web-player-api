from typing import Annotated, Final

from pydantic import TypeAdapter
import typer

from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    AlbumDetails,
    AlbumTrack,
    ArtistDetails,
    PlaylistDetails,
    PlaylistItem,
    TrackContributor,
    TrackDetails,
)
from spotify_web_player_api.lifespan.command import render_use_case
from spotify_web_player_api.spotify.catalogue.schemas import SearchResults

catalogue_command_line: Final = typer.Typer(no_args_is_help=True, add_completion=False)


@catalogue_command_line.command("search")
def run_search_command(
    context: typer.Context,
    query: Annotated[str, typer.Argument()],
    limit: Annotated[int, typer.Option(min=1, max=50)] = 10,
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.catalogue.search(query, limit=limit),
        result_adapter=TypeAdapter(SearchResults),
    )


@catalogue_command_line.command("track")
def run_track_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.catalogue.get_track(reference),
        result_adapter=TypeAdapter(TrackDetails),
    )


@catalogue_command_line.command("track-credits")
def run_track_credits_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.catalogue.list_track_credits(reference),
        result_adapter=TypeAdapter(list[TrackContributor]),
    )


@catalogue_command_line.command("album")
def run_album_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.catalogue.get_album(reference),
        result_adapter=TypeAdapter(AlbumDetails),
    )


@catalogue_command_line.command("album-tracks")
def run_album_tracks_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.catalogue.list_album_tracks(reference),
        result_adapter=TypeAdapter(list[AlbumTrack]),
    )


@catalogue_command_line.command("artist")
def run_artist_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.catalogue.get_artist(reference),
        result_adapter=TypeAdapter(ArtistDetails),
    )


@catalogue_command_line.command("playlist")
def run_playlist_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.catalogue.get_playlist(reference),
        result_adapter=TypeAdapter(PlaylistDetails),
    )


@catalogue_command_line.command("playlist-items")
def run_playlist_items_command(
    context: typer.Context,
    reference: Annotated[str, typer.Argument()],
    maximum_count: Annotated[int | None, typer.Option(min=1)] = None,
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.catalogue.list_playlist_items(reference, maximum_count=maximum_count),
        result_adapter=TypeAdapter(list[PlaylistItem]),
    )
