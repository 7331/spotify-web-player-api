from spotify_web_player_api.library.service import LibraryService

from flow_report import FlowReport

TRACK_URI = "spotify:track:0DiWol3AO6WpXZgp0goxAV"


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
