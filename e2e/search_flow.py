from spotify_web_player_api.catalogue.service import CatalogueService

from flow_report import FlowReport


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
