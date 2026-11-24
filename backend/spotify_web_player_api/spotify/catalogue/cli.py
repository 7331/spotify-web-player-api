from collections.abc import Awaitable, Callable
from typing import Annotated

import httpx
from pydantic import TypeAdapter
import typer
import uvloop

from spotify_web_player_api.infrastructure.spotify_api.errors import SpotifyApiError
from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    AlbumDetails,
    AlbumTrack,
    ArtistDetails,
    PlaylistDetails,
    PlaylistItem,
    TrackContributor,
    TrackDetails,
)
from spotify_web_player_api.spotify.catalogue.errors import CatalogueError
from spotify_web_player_api.spotify.catalogue.service import CatalogueService
from spotify_web_player_api.spotify.catalogue.types import SearchResults

catalogue_command_line = typer.Typer(no_args_is_help=True, add_completion=False)


async def run_use_case[ResultT](use_case: Callable[[CatalogueService], Awaitable[ResultT]]) -> ResultT:
    async with CatalogueService.open() as catalogue:
        return await use_case(catalogue)


def render_use_case[ResultT](
    use_case: Callable[[CatalogueService], Awaitable[ResultT]], *, result_adapter: TypeAdapter[ResultT]
) -> None:
    try:
        result = uvloop.run(run_use_case(use_case))
    except (SpotifyApiError, CatalogueError, httpx.TransportError) as error:
        typer.secho(f"{type(error).__name__}: {error}", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1) from error
    typer.echo(result_adapter.dump_json(result, indent=2).decode())


@catalogue_command_line.command("search")
def render_search(
    query: Annotated[str, typer.Argument()], limit: Annotated[int, typer.Option(min=1, max=50)] = 10
) -> None:
    render_use_case(lambda catalogue: catalogue.search(query, limit=limit), result_adapter=TypeAdapter(SearchResults))


@catalogue_command_line.command("track")
def render_track(reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(lambda catalogue: catalogue.get_track(reference), result_adapter=TypeAdapter(TrackDetails))


@catalogue_command_line.command("track-credits")
def render_track_credits(reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        lambda catalogue: catalogue.list_track_credits(reference), result_adapter=TypeAdapter(list[TrackContributor])
    )


@catalogue_command_line.command("album")
def render_album(reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(lambda catalogue: catalogue.get_album(reference), result_adapter=TypeAdapter(AlbumDetails))


@catalogue_command_line.command("album-tracks")
def render_album_tracks(reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(
        lambda catalogue: catalogue.list_album_tracks(reference), result_adapter=TypeAdapter(list[AlbumTrack])
    )


@catalogue_command_line.command("artist")
def render_artist(reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(lambda catalogue: catalogue.get_artist(reference), result_adapter=TypeAdapter(ArtistDetails))


@catalogue_command_line.command("playlist")
def render_playlist(reference: Annotated[str, typer.Argument()]) -> None:
    render_use_case(lambda catalogue: catalogue.get_playlist(reference), result_adapter=TypeAdapter(PlaylistDetails))


@catalogue_command_line.command("playlist-items")
def render_playlist_items(
    reference: Annotated[str, typer.Argument()],
    maximum_count: Annotated[int | None, typer.Option(min=1)] = None,
) -> None:
    render_use_case(
        lambda catalogue: catalogue.list_playlist_items(reference, maximum_count=maximum_count),
        result_adapter=TypeAdapter(list[PlaylistItem]),
    )
