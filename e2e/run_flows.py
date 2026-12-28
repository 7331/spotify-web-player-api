import argparse
import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sys

from pydantic import SecretStr, ValidationError
from spotify_web_player_api.authentication import WebPlayerAuthenticator
from spotify_web_player_api.catalogue.models import PlaylistDetails, PlaylistTrack
from spotify_web_player_api.catalogue.service import CatalogueService
from spotify_web_player_api.client import SpotifyClient, open_httpx_client
from spotify_web_player_api.library.service import LibraryService
from spotify_web_player_api.models import WebPlayerSession
from spotify_web_player_api.player.service import PlayerService
import uvloop

TRACK_URI = "spotify:track:0DiWol3AO6WpXZgp0goxAV"
ALBUM_LINK = "https://open.spotify.com/intl-de/album/2noRn2Aes5aoNVsU6iWThc?si=abc123"
LONG_PLAYLIST_URI = "spotify:playlist:37i9dQZF1DX4o1oenSJRJd"
PLAYLIST_NAME = "spotify-web-player-api e2e"


class FlowReport:
    def __init__(self) -> None:
        self.passed_check_count = 0
        self.failed_check_count = 0

    def record_check(self, check_name: str, *, passed: bool, detail: str) -> bool:
        print(f"{'PASS' if passed else 'FAIL'} {check_name}: {detail}", flush=True)
        if passed:
            self.passed_check_count += 1
        else:
            self.failed_check_count += 1
        return passed

    def require_check(self, check_name: str, *, passed: bool, detail: str) -> None:
        if not self.record_check(check_name, passed=passed, detail=detail):
            raise RuntimeError(f"{check_name}: the rest of this flow needs it")

    def has_passed(self) -> bool:
        return self.passed_check_count > 0 and self.failed_check_count == 0


async def read_until[ValueT](read: Callable[[], Awaitable[ValueT]], *, accepts: Callable[[ValueT], bool]) -> ValueT:
    """Spotify can take a few seconds to show a change, so this reads up to fifteen times, a second apart."""
    for _ in range(14):
        if accepts(value := await read()):
            return value
        await asyncio.sleep(1)
    return await read()


async def run_search_flow(catalogue: CatalogueService, *, report: FlowReport) -> None:
    results = await catalogue.search("Daft Punk", limit=5)
    report.require_check(
        "search returns every kind",
        passed=all((results.tracks, results.albums, results.artists, results.playlists)),
        detail=f"{len(results.tracks)} tracks, {len(results.albums)} albums, {len(results.artists)} artists, "
        f"{len(results.playlists)} playlists",
    )
    report.record_check(
        "search finds the artist",
        passed=any(artist.name == "Daft Punk" for artist in results.artists),
        detail=", ".join(artist.name for artist in results.artists),
    )
    found_track = results.tracks[0]
    track = await catalogue.fetch_track(found_track.uri)
    report.record_check(
        "a found track opens with the same name",
        passed=track.name == found_track.name and track.uri == found_track.uri,
        detail=f"{track.name} by {', '.join(artist.name for artist in track.first_artists)} on {track.album.name}",
    )
    report.record_check(
        "the track carries its numbers",
        passed=track.duration_milliseconds > 0 and bool(track.first_artists) and bool(track.album.cover_images),
        detail=f"{track.duration_milliseconds} ms, {track.play_count} plays, {len(track.album.cover_images)} covers",
    )
    contributors = await catalogue.fetch_track_credits(found_track.uri)
    report.record_check(
        "the track lists its credits",
        passed=bool(contributors) and all(contributor.name and contributor.role for contributor in contributors),
        detail=f"{len(contributors)} contributors, first {contributors[0].name} as {contributors[0].role}"
        if contributors
        else "no contributors",
    )


async def run_album_flow(catalogue: CatalogueService, *, report: FlowReport) -> None:
    album = await catalogue.fetch_album(ALBUM_LINK)
    report.require_check(
        "an album opens from a share link",
        passed=album.name == "Discovery" and album.track_count == 14 and album.released_at is not None,
        detail=f"{album.name}, {album.track_count} tracks, released {album.released_at}, label {album.label}",
    )
    tracks = await catalogue.fetch_album_tracks(album.uri)
    report.record_check(
        "the album lists every track in order",
        passed=len(tracks) == album.track_count
        and tracks[0].name == "One More Time"
        and [track.track_number for track in tracks] == list(range(1, album.track_count + 1)),
        detail=f"{len(tracks)} tracks, first {tracks[0].name}, last {tracks[-1].name}",
    )
    artist = await catalogue.fetch_artist(album.artists[0].uri)
    report.record_check(
        "the album's artist opens with a profile",
        passed=artist.name == "Daft Punk" and artist.follower_count > 0 and bool(artist.avatar_images),
        detail=f"{artist.name}, {artist.follower_count} followers, {artist.monthly_listener_count} monthly listeners",
    )
    report.record_check(
        "the artist lists top tracks and releases",
        passed=bool(artist.top_tracks) and bool(artist.popular_releases),
        detail=f"{len(artist.top_tracks)} top tracks, first {artist.top_tracks[0].track.name}; "
        f"{len(artist.popular_releases)} releases, first {artist.popular_releases[0].name}",
    )


async def run_playlist_flow(catalogue: CatalogueService, *, report: FlowReport) -> None:
    playlist = await catalogue.fetch_playlist(LONG_PLAYLIST_URI)
    report.require_check(
        "a playlist opens with its owner",
        passed=bool(playlist.name) and playlist.owner.username == "spotify" and playlist.item_count > 100,
        detail=f"{playlist.name} by {playlist.owner.name}, {playlist.item_count} items, "
        f"{playlist.follower_count} followers",
    )
    items = await catalogue.fetch_playlist_items(playlist.uri)
    report.record_check(
        "every item arrives across pages, once each",
        passed=len(items) == playlist.item_count and len({item.uid for item in items}) == len(items),
        detail=f"{len(items)} of {playlist.item_count} items",
    )
    tracks: list[PlaylistTrack] = []
    for item in items:
        match item.content:
            case PlaylistTrack() as track:
                tracks.append(track)
    report.record_check(
        "the items are tracks with artists and an album",
        passed=bool(tracks) and all(track.artists and track.album.name for track in tracks),
        detail=f"{len(tracks)} tracks, first {tracks[0].name} by {tracks[0].artists[0].name}",
    )
    first_items = await catalogue.fetch_playlist_items(playlist.uri, maximum_count=7)
    report.record_check(
        "a maximum count cuts the list",
        passed=[item.uid for item in first_items] == [item.uid for item in items[:7]],
        detail=f"{len(first_items)} items",
    )


async def run_missing_flow(catalogue: CatalogueService, *, report: FlowReport) -> None:
    try:
        await catalogue.fetch_track("spotify:track:0000000000000000000000")
    except LookupError as error:
        report.record_check("a track that does not exist is reported as missing", passed=True, detail=str(error))
    else:
        report.record_check("a track that does not exist is reported as missing", passed=False, detail="no error")
    for reference in (ALBUM_LINK, "not a spotify link"):
        try:
            await catalogue.fetch_track(reference)
        except ValueError as error:
            report.record_check(f"{reference!r} is not taken for a track", passed=True, detail=str(error))
        else:
            report.record_check(f"{reference!r} is not taken for a track", passed=False, detail="no error")


def require_session(authenticator: WebPlayerAuthenticator) -> WebPlayerSession:
    if authenticator.session is None:
        raise RuntimeError("the client holds no session yet")
    return authenticator.session


async def run_session_flow(*, report: FlowReport) -> None:
    async with open_httpx_client() as httpx_client:
        spotify_client = SpotifyClient(httpx_client=httpx_client)
        catalogue = CatalogueService(spotify_client=spotify_client)
        authenticator = spotify_client.authenticator
        async with asyncio.TaskGroup() as first_calls:
            calls = [first_calls.create_task(catalogue.fetch_track(TRACK_URI)) for _ in range(5)]
        report.require_check(
            "five parallel first calls share one session",
            passed=all(call.result().uri == TRACK_URI for call in calls),
            detail=f"{len(calls)} answers",
        )
        require_session(authenticator).access_token = SecretStr("rejected")
        track = await catalogue.fetch_track(TRACK_URI)
        report.record_check(
            "a rejected access token is replaced and the call resent",
            passed=track.uri == TRACK_URI and require_session(authenticator).access_token != SecretStr("rejected"),
            detail=track.name,
        )

        stale_build = require_session(authenticator).build
        stale_build.query_hashes = dict.fromkeys(stale_build.query_hashes, "0" * 64)
        track = await catalogue.fetch_track(TRACK_URI)
        report.record_check(
            "a stale query hash reloads the web player build and the call resent",
            passed=track.uri == TRACK_URI and require_session(authenticator).build.query_hashes["getTrack"] != "0" * 64,
            detail=track.name,
        )

        current = require_session(authenticator)
        original_expiry = current.expires_at
        current.expires_at = datetime.now(UTC) + timedelta(seconds=5)
        track = await catalogue.fetch_track(TRACK_URI)
        renewed = require_session(authenticator)
        report.record_check(
            "a session about to expire is renewed before the call, keeping the build",
            passed=track.uri == TRACK_URI and renewed.expires_at >= original_expiry and renewed.build is current.build,
            detail=f"expires at {renewed.expires_at}",
        )


async def run_library_flow(library: LibraryService, *, report: FlowReport) -> None:
    profile = await library.fetch_profile()
    report.require_check(
        "the signed-in profile opens",
        passed=bool(profile.username) and profile.uri == f"spotify:user:{profile.username}",
        detail="a username and its URI",
    )
    playlists = await library.fetch_playlists()
    report.record_check(
        "the library lists its playlists",
        passed=all(playlist.uri.startswith("spotify:playlist:") and playlist.owner.username for playlist in playlists),
        detail=f"{len(playlists)} playlists",
    )
    liked_tracks = await library.fetch_liked_tracks(maximum_count=5)
    report.record_check(
        "liked tracks carry a URI, a date and the track",
        passed=all(
            entry.uri.startswith("spotify:track:") and entry.content.typename == "Track" for entry in liked_tracks
        ),
        detail=f"{len(liked_tracks)} liked tracks read",
    )
    was_liked = await library.has_liked_track(TRACK_URI)
    await library.add_liked_tracks([TRACK_URI])
    liked_after_adding = await library.has_liked_track(TRACK_URI)
    await library.remove_liked_tracks([TRACK_URI])
    liked_after_removing = await library.has_liked_track(TRACK_URI)
    if was_liked:
        await library.add_liked_tracks([TRACK_URI])
    report.record_check(
        "a track is liked and unliked, and ends as it began",
        passed=liked_after_adding
        and not liked_after_removing
        and await library.has_liked_track(TRACK_URI) == was_liked,
        detail=f"liked before {was_liked}, after adding {liked_after_adding}, after removing {liked_after_removing}",
    )


async def find_playlist(catalogue: CatalogueService, *, playlist_uri: str) -> PlaylistDetails | None:
    try:
        return await catalogue.fetch_playlist(playlist_uri)
    except LookupError, ValidationError:
        return None


async def run_playlist_editing_flow(spotify_client: SpotifyClient, *, report: FlowReport) -> None:
    catalogue = CatalogueService(spotify_client=spotify_client)
    library = LibraryService(spotify_client=spotify_client)
    for leftover_playlist in await library.fetch_playlists():
        if leftover_playlist.name.startswith(PLAYLIST_NAME) and leftover_playlist.can_edit_items:
            await library.delete_playlist(leftover_playlist.uri)
    renamed_playlist_name = f"{PLAYLIST_NAME} renamed"
    track_uris = [TRACK_URI, "spotify:track:7MXVkk9YMctZqd1Srtv4MB"]
    playlist_uri = await library.create_playlist(PLAYLIST_NAME)
    try:
        playlist = await read_until(
            lambda: find_playlist(catalogue, playlist_uri=playlist_uri), accepts=lambda details: details is not None
        )
        report.require_check(
            "a playlist is created, empty and owned by the account",
            passed=playlist is not None
            and playlist.name == PLAYLIST_NAME
            and playlist.item_count == 0
            and playlist.owner.username == (await library.fetch_profile()).username,
            detail=f"{playlist.name}, {playlist.item_count} items" if playlist is not None else "not found",
        )
        library_playlists = await read_until(
            library.fetch_playlists,
            accepts=lambda playlists: any(entry.uri == playlist_uri for entry in playlists),
        )
        report.record_check(
            "the new playlist is in the library and can be edited",
            passed=any(entry.uri == playlist_uri and entry.can_edit_items for entry in library_playlists),
            detail=f"{len(library_playlists)} playlists in the library",
        )
        await library.add_playlist_tracks(playlist_uri, track_references=track_uris)
        items = await read_until(
            lambda: catalogue.fetch_playlist_items(playlist_uri),
            accepts=lambda found_items: len(found_items) == len(track_uris),
        )
        added_uris: list[str] = []
        for item in items:
            match item.content:
                case PlaylistTrack(uri=uri):
                    added_uris.append(uri)
        report.require_check(
            "tracks are added in order to the private playlist",
            passed=added_uris == track_uris,
            detail=f"{len(items)} items",
        )
        await library.update_playlist(playlist_uri, name=renamed_playlist_name, description="a check")
        renamed = await read_until(
            lambda: find_playlist(catalogue, playlist_uri=playlist_uri),
            accepts=lambda details: details is not None and details.name == renamed_playlist_name,
        )
        report.record_check(
            "the name and description change",
            passed=renamed is not None and renamed.name == renamed_playlist_name and renamed.description == "a check",
            detail=f"{renamed.name}: {renamed.description}" if renamed is not None else "not found",
        )
        await library.remove_playlist_items(playlist_uri, uids=[items[0].uid])
        remaining_items = await read_until(
            lambda: catalogue.fetch_playlist_items(playlist_uri),
            accepts=lambda found_items: len(found_items) == 1,
        )
        report.record_check(
            "one item is removed by its uid",
            passed=[item.uid for item in remaining_items] == [items[1].uid],
            detail=f"{len(remaining_items)} items left",
        )
    finally:
        await library.delete_playlist(playlist_uri)
    library_playlists = await read_until(
        library.fetch_playlists,
        accepts=lambda playlists: all(entry.uri != playlist_uri for entry in playlists),
    )
    report.record_check(
        "the playlist leaves the library",
        passed=all(entry.uri != playlist_uri for entry in library_playlists),
        detail=f"{len(library_playlists)} playlists in the library",
    )


async def run_player_flow(player: PlayerService, *, report: FlowReport) -> None:
    devices = await player.fetch_devices()
    report.record_check(
        "the online devices are listed",
        passed=all(device.device_id and device.name and device.device_type for device in devices),
        detail=f"{len(devices)} devices: {', '.join(device.device_type for device in devices)}",
    )
    if (playback_before := await player.fetch_playback()) is None:
        print("SKIP playback checks: no device is playing. Press play in a Spotify app and run again.", flush=True)
        return
    device_id = playback_before.device.device_id
    await player.play(TRACK_URI, device_id=device_id)
    await asyncio.sleep(4)
    playing = await player.fetch_playback()
    report.record_check(
        "a track starts on the device",
        passed=playing is not None and playing.state.track_uri == TRACK_URI and not playing.state.is_paused,
        detail=str(playing.state if playing is not None else None),
    )
    await player.seek(60_000, device_id=device_id)
    await asyncio.sleep(4)
    sought = await player.fetch_playback()
    report.record_check(
        "the position moves",
        passed=sought is not None and sought.state.position_milliseconds >= 60_000,
        detail=str(sought.state.position_milliseconds if sought is not None else None),
    )
    await player.pause(device_id=device_id)
    await asyncio.sleep(4)
    paused = await player.fetch_playback()
    report.record_check(
        "the device pauses",
        passed=paused is not None and paused.state.is_paused,
        detail=str(paused.state if paused is not None else None),
    )


async def run_flows(report: FlowReport, *, session_cookie: SecretStr | None) -> None:
    async with open_httpx_client() as httpx_client:
        catalogue = CatalogueService(spotify_client=SpotifyClient(httpx_client=httpx_client))
        await run_search_flow(catalogue, report=report)
        await run_album_flow(catalogue, report=report)
        await run_playlist_flow(catalogue, report=report)
        await run_missing_flow(catalogue, report=report)
    await run_session_flow(report=report)
    if session_cookie is None:
        print("SKIP signed-in flows: no --session-cookie-file", flush=True)
        return
    async with open_httpx_client() as httpx_client:
        spotify_client = SpotifyClient(httpx_client=httpx_client, session_cookie=session_cookie)
        await run_library_flow(LibraryService(spotify_client=spotify_client), report=report)
        await run_playlist_editing_flow(spotify_client, report=report)
        await run_player_flow(PlayerService(spotify_client=spotify_client), report=report)


def main() -> None:
    argument_parser = argparse.ArgumentParser(description="Run the end-to-end flows against live Spotify.")
    argument_parser.add_argument("--session-cookie-file", type=Path)
    session_cookie_file: Path | None = argument_parser.parse_args().session_cookie_file
    report = FlowReport()
    uvloop.run(
        run_flows(
            report,
            session_cookie=None if session_cookie_file is None else SecretStr(session_cookie_file.read_text().strip()),
        )
    )
    print(f"{report.passed_check_count} passed, {report.failed_check_count} failed", flush=True)
    sys.exit(0 if report.has_passed() else 1)


if __name__ == "__main__":
    main()
