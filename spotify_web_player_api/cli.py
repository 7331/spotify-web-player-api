from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Final

import typer
lazy import httpx
lazy from pydantic import SecretStr
lazy from pydantic_core import to_json
lazy import uvloop
lazy from websockets.exceptions import WebSocketException

lazy from spotify_web_player_api.catalogue.service import CatalogueService
lazy from spotify_web_player_api.client import SpotifyClient, open_httpx_client
lazy from spotify_web_player_api.library.service import LibraryService
lazy from spotify_web_player_api.player.service import PlayerService

command_line: Final = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    help="Search Spotify, change your library and playlists, and control your devices. Answers are JSON on stdout.",
)

Reference = Annotated[str, typer.Argument()]
MaximumCount = Annotated[int | None, typer.Option(min=1)]
DeviceOption = Annotated[str | None, typer.Option(help="A device identifier from `devices`")]


@command_line.callback()
def choose_account(
    context: typer.Context,
    *,
    session_cookie_file: Annotated[
        Path | None,
        typer.Option(exists=True, dir_okay=False, help="A file holding the sp_dc cookie of a signed-in account"),
    ] = None,
) -> None:
    context.obj = session_cookie_file


async def ask_spotify[ResultT](
    operation: Callable[[SpotifyClient], Awaitable[ResultT]], *, session_cookie: SecretStr | None
) -> ResultT:
    async with open_httpx_client() as httpx_client:
        return await operation(SpotifyClient(httpx_client=httpx_client, session_cookie=session_cookie))


def print_result[ResultT](context: typer.Context, *, operation: Callable[[SpotifyClient], Awaitable[ResultT]]) -> None:
    """Asks Spotify and prints the answer as JSON, or the error in red."""
    session_cookie_file: Path | None = context.obj
    try:
        session_cookie = SecretStr(session_cookie_file.read_text().strip()) if session_cookie_file else None
        result = uvloop.run(ask_spotify(operation, session_cookie=session_cookie))
    except (httpx.HTTPError, WebSocketException, OSError, ValueError, LookupError, RuntimeError) as error:
        typer.secho(f"{type(error).__name__}: {error}", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1) from error
    typer.echo(to_json(result, by_alias=False, indent=2))


@command_line.command("search")
def run_search_command(
    context: typer.Context,
    query: Annotated[str, typer.Argument()],
    limit: Annotated[int, typer.Option(min=1, max=50)] = 10,
) -> None:
    print_result(context, operation=lambda client: CatalogueService(spotify_client=client).search(query, limit=limit))


@command_line.command("track")
def run_track_command(context: typer.Context, reference: Reference) -> None:
    print_result(context, operation=lambda client: CatalogueService(spotify_client=client).fetch_track(reference))


@command_line.command("track-credits")
def run_track_credits_command(context: typer.Context, reference: Reference) -> None:
    print_result(
        context, operation=lambda client: CatalogueService(spotify_client=client).fetch_track_credits(reference)
    )


@command_line.command("album")
def run_album_command(context: typer.Context, reference: Reference) -> None:
    print_result(context, operation=lambda client: CatalogueService(spotify_client=client).fetch_album(reference))


@command_line.command("album-tracks")
def run_album_tracks_command(context: typer.Context, reference: Reference) -> None:
    print_result(
        context, operation=lambda client: CatalogueService(spotify_client=client).fetch_album_tracks(reference)
    )


@command_line.command("artist")
def run_artist_command(context: typer.Context, reference: Reference) -> None:
    print_result(context, operation=lambda client: CatalogueService(spotify_client=client).fetch_artist(reference))


@command_line.command("playlist")
def run_playlist_command(context: typer.Context, reference: Reference) -> None:
    print_result(context, operation=lambda client: CatalogueService(spotify_client=client).fetch_playlist(reference))


@command_line.command("playlist-items")
def run_playlist_items_command(
    context: typer.Context, reference: Reference, maximum_count: MaximumCount = None
) -> None:
    print_result(
        context,
        operation=lambda client: CatalogueService(spotify_client=client).fetch_playlist_items(
            reference, maximum_count=maximum_count
        ),
    )


@command_line.command("profile")
def run_profile_command(context: typer.Context) -> None:
    print_result(context, operation=lambda client: LibraryService(spotify_client=client).fetch_profile())


@command_line.command("my-playlists")
def run_my_playlists_command(context: typer.Context) -> None:
    print_result(context, operation=lambda client: LibraryService(spotify_client=client).fetch_playlists())


@command_line.command("liked-tracks")
def run_liked_tracks_command(context: typer.Context, maximum_count: MaximumCount = None) -> None:
    print_result(
        context,
        operation=lambda client: LibraryService(spotify_client=client).fetch_liked_tracks(maximum_count=maximum_count),
    )


@command_line.command("is-liked")
def run_is_liked_command(context: typer.Context, reference: Reference) -> None:
    print_result(context, operation=lambda client: LibraryService(spotify_client=client).has_liked_track(reference))


@command_line.command("like")
def run_like_command(context: typer.Context, references: Annotated[list[str], typer.Argument()]) -> None:
    print_result(context, operation=lambda client: LibraryService(spotify_client=client).add_liked_tracks(references))


@command_line.command("unlike")
def run_unlike_command(context: typer.Context, references: Annotated[list[str], typer.Argument()]) -> None:
    print_result(
        context, operation=lambda client: LibraryService(spotify_client=client).remove_liked_tracks(references)
    )


@command_line.command("playlist-create")
def run_playlist_create_command(context: typer.Context, name: Annotated[str, typer.Argument()]) -> None:
    print_result(context, operation=lambda client: LibraryService(spotify_client=client).create_playlist(name))


@command_line.command("playlist-update")
def run_playlist_update_command(
    context: typer.Context,
    reference: Reference,
    name: Annotated[str | None, typer.Option()] = None,
    description: Annotated[str | None, typer.Option()] = None,
) -> None:
    print_result(
        context,
        operation=lambda client: LibraryService(spotify_client=client).update_playlist(
            reference, name=name, description=description
        ),
    )


@command_line.command("playlist-add")
def run_playlist_add_command(
    context: typer.Context, reference: Reference, track_references: Annotated[list[str], typer.Argument()]
) -> None:
    print_result(
        context,
        operation=lambda client: LibraryService(spotify_client=client).add_playlist_tracks(
            reference, track_references=track_references
        ),
    )


@command_line.command("playlist-remove")
def run_playlist_remove_command(
    context: typer.Context, reference: Reference, uids: Annotated[list[str], typer.Argument()]
) -> None:
    print_result(
        context,
        operation=lambda client: LibraryService(spotify_client=client).remove_playlist_items(reference, uids=uids),
    )


@command_line.command("playlist-delete")
def run_playlist_delete_command(context: typer.Context, reference: Reference) -> None:
    print_result(context, operation=lambda client: LibraryService(spotify_client=client).delete_playlist(reference))


@command_line.command("devices")
def run_devices_command(context: typer.Context) -> None:
    print_result(context, operation=lambda client: PlayerService(spotify_client=client).fetch_devices())


@command_line.command("playback")
def run_playback_command(context: typer.Context) -> None:
    print_result(context, operation=lambda client: PlayerService(spotify_client=client).fetch_playback())


@command_line.command("play")
def run_play_command(context: typer.Context, reference: Reference, device_id: DeviceOption = None) -> None:
    print_result(
        context, operation=lambda client: PlayerService(spotify_client=client).play(reference, device_id=device_id)
    )


@command_line.command("pause")
def run_pause_command(context: typer.Context, device_id: DeviceOption = None) -> None:
    print_result(context, operation=lambda client: PlayerService(spotify_client=client).pause(device_id=device_id))


@command_line.command("resume")
def run_resume_command(context: typer.Context, device_id: DeviceOption = None) -> None:
    print_result(context, operation=lambda client: PlayerService(spotify_client=client).resume(device_id=device_id))


@command_line.command("next")
def run_next_command(context: typer.Context, device_id: DeviceOption = None) -> None:
    print_result(
        context, operation=lambda client: PlayerService(spotify_client=client).skip_to_next(device_id=device_id)
    )


@command_line.command("previous")
def run_previous_command(context: typer.Context, device_id: DeviceOption = None) -> None:
    print_result(
        context, operation=lambda client: PlayerService(spotify_client=client).skip_to_previous(device_id=device_id)
    )


@command_line.command("seek")
def run_seek_command(
    context: typer.Context,
    position_milliseconds: Annotated[int, typer.Argument(min=0)],
    device_id: DeviceOption = None,
) -> None:
    print_result(
        context,
        operation=lambda client: PlayerService(spotify_client=client).seek(position_milliseconds, device_id=device_id),
    )


@command_line.command("volume")
def run_volume_command(
    context: typer.Context,
    volume_percent: Annotated[int, typer.Argument(min=0, max=100)],
    device_id: DeviceOption = None,
) -> None:
    print_result(
        context,
        operation=lambda client: PlayerService(spotify_client=client).set_volume(volume_percent, device_id=device_id),
    )
