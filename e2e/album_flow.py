from spotify_web_player_api.catalogue.service import CatalogueService

from flow_report import FlowReport

DISCOVERY_ALBUM_LINK = "https://open.spotify.com/intl-de/album/2noRn2Aes5aoNVsU6iWThc?si=abc123"


async def run_album_flow(catalogue: CatalogueService, *, report: FlowReport) -> None:
    album = await catalogue.fetch_album(DISCOVERY_ALBUM_LINK)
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
