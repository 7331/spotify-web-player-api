from typing import Annotated, Final

import typer

from spotify_web_player_api.command import SpotifyCommand
lazy from spotify_web_player_api.catalogue.service import CatalogueService

catalogue_command_line: Final = typer.Typer(no_args_is_help=True, add_completion=False)


@catalogue_command_line.command("search")
def run_search_command(
    context: typer.Context,
    query: Annotated[str, typer.Argument()],
    limit: Annotated[int, typer.Option(min=1, max=50)] = 10,
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: CatalogueService(spotify_client=spotify_client).search(query, limit=limit)
    )


@catalogue_command_line.command("track")
def run_track_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: CatalogueService(spotify_client=spotify_client).fetch_track(reference)
    )


@catalogue_command_line.command("track-credits")
def run_track_credits_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: CatalogueService(spotify_client=spotify_client).fetch_track_credits(reference)
    )


@catalogue_command_line.command("album")
def run_album_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: CatalogueService(spotify_client=spotify_client).fetch_album(reference)
    )


@catalogue_command_line.command("album-tracks")
def run_album_tracks_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: CatalogueService(spotify_client=spotify_client).fetch_album_tracks(reference)
    )


@catalogue_command_line.command("artist")
def run_artist_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: CatalogueService(spotify_client=spotify_client).fetch_artist(reference)
    )


@catalogue_command_line.command("playlist")
def run_playlist_command(context: typer.Context, reference: Annotated[str, typer.Argument()]) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: CatalogueService(spotify_client=spotify_client).fetch_playlist(reference)
    )


@catalogue_command_line.command("playlist-items")
def run_playlist_items_command(
    context: typer.Context,
    reference: Annotated[str, typer.Argument()],
    maximum_count: Annotated[int | None, typer.Option(min=1)] = None,
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: CatalogueService(spotify_client=spotify_client).fetch_playlist_items(
            reference, maximum_count=maximum_count
        )
    )
