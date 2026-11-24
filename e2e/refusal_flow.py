from spotify_web_player_api import CatalogueService, InvalidSpotifyReferenceError, SpotifyApiNotFoundError

from flow_report import FlowReport

MISSING_TRACK_URI = "spotify:track:0000000000000000000000"
ALBUM_LINK = "https://open.spotify.com/album/2noRn2Aes5aoNVsU6iWThc"


async def run_refusal_flow(catalogue: CatalogueService, *, report: FlowReport) -> None:
    try:
        await catalogue.get_track(MISSING_TRACK_URI)
    except SpotifyApiNotFoundError as error:
        report.record_check("a track that does not exist is refused as not found", passed=True, detail=str(error))
    else:
        report.record_check("a track that does not exist is refused as not found", passed=False, detail="no error")
    for reference in (ALBUM_LINK, "not a spotify link"):
        try:
            await catalogue.get_track(reference)
        except InvalidSpotifyReferenceError as error:
            report.record_check(f"{reference!r} is refused as a track reference", passed=True, detail=str(error))
        else:
            report.record_check(f"{reference!r} is refused as a track reference", passed=False, detail="no error")
