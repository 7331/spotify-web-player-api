from spotify_web_player_api.catalogue.models import PlaylistTrack
from spotify_web_player_api.catalogue.service import CatalogueService

from flow_report import FlowReport

LONG_PLAYLIST_URI = "spotify:playlist:37i9dQZF1DX4o1oenSJRJd"
PAGE_SIZE = 100


async def run_playlist_flow(catalogue: CatalogueService, *, report: FlowReport) -> None:
    playlist = await catalogue.fetch_playlist(LONG_PLAYLIST_URI)
    report.require_check(
        "a playlist opens with its owner",
        passed=bool(playlist.name) and playlist.owner.username == "spotify" and playlist.item_count > PAGE_SIZE,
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
