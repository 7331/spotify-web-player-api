from spotify_web_player_api import (
    PlaylistDetails,
    SpotifyApiNotFoundError,
    SpotifyApiResponseError,
    SpotifyServices,
)

from eventually import read_until
from flow_report import FlowReport

PLAYLIST_NAME = "spotify-web-player-api e2e"
RENAMED_PLAYLIST_NAME = f"{PLAYLIST_NAME} renamed"
TRACK_URIS = ["spotify:track:0DiWol3AO6WpXZgp0goxAV", "spotify:track:7MXVkk9YMctZqd1Srtv4MB"]


async def find_playlist(spotify: SpotifyServices, *, playlist_uri: str) -> PlaylistDetails | None:
    try:
        return await spotify.catalogue.get_playlist(playlist_uri)
    except SpotifyApiNotFoundError, SpotifyApiResponseError:
        return None


async def run_playlist_editing_flow(spotify: SpotifyServices, *, report: FlowReport) -> None:
    for leftover_playlist in await spotify.library.list_playlists():
        if leftover_playlist.name.startswith(PLAYLIST_NAME) and leftover_playlist.can_edit_items:
            await spotify.playlists.delete_playlist(leftover_playlist.uri)
    playlist_uri = await spotify.playlists.create_playlist(PLAYLIST_NAME)
    try:
        playlist = await read_until(
            lambda: find_playlist(spotify, playlist_uri=playlist_uri), accepts=lambda details: details is not None
        )
        report.require_check(
            "a playlist is created, empty and owned by the account",
            passed=playlist is not None
            and playlist.name == PLAYLIST_NAME
            and playlist.item_count == 0
            and playlist.owner.username == (await spotify.library.get_profile()).username,
            detail=f"{playlist.name}, {playlist.item_count} items" if playlist is not None else "not found",
        )
        library_playlists = await read_until(
            spotify.library.list_playlists,
            accepts=lambda playlists: any(entry.uri == playlist_uri for entry in playlists),
        )
        report.record_check(
            "the new playlist is in the library and can be edited",
            passed=any(entry.uri == playlist_uri and entry.can_edit_items for entry in library_playlists),
            detail=f"{len(library_playlists)} playlists in the library",
        )
        await spotify.playlists.add_tracks(playlist_uri, track_references=TRACK_URIS)
        items = await read_until(
            lambda: spotify.catalogue.list_playlist_items(playlist_uri),
            accepts=lambda found_items: len(found_items) == len(TRACK_URIS),
        )
        report.require_check(
            "tracks are added in order to the private playlist",
            passed=[item.track.uri for item in items if item.track is not None] == TRACK_URIS,
            detail=f"{len(items)} items",
        )
        await spotify.playlists.update_playlist(playlist_uri, name=RENAMED_PLAYLIST_NAME, description="a check")
        renamed = await read_until(
            lambda: find_playlist(spotify, playlist_uri=playlist_uri),
            accepts=lambda details: details is not None and details.name == RENAMED_PLAYLIST_NAME,
        )
        report.record_check(
            "the name and description change",
            passed=renamed is not None and renamed.name == RENAMED_PLAYLIST_NAME and renamed.description == "a check",
            detail=f"{renamed.name}: {renamed.description}" if renamed is not None else "not found",
        )
        await spotify.playlists.remove_items(playlist_uri, uids=[items[0].uid])
        remaining_items = await read_until(
            lambda: spotify.catalogue.list_playlist_items(playlist_uri),
            accepts=lambda found_items: len(found_items) == 1,
        )
        report.record_check(
            "one item is removed by its uid",
            passed=[item.uid for item in remaining_items] == [items[1].uid],
            detail=f"{len(remaining_items)} items left",
        )
    finally:
        await spotify.playlists.delete_playlist(playlist_uri)
    library_playlists = await read_until(
        spotify.library.list_playlists,
        accepts=lambda playlists: all(entry.uri != playlist_uri for entry in playlists),
    )
    report.record_check(
        "the playlist leaves the library",
        passed=all(entry.uri != playlist_uri for entry in library_playlists),
        detail=f"{len(library_playlists)} playlists in the library",
    )
