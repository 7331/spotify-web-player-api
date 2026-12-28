from spotify_web_player_api.catalogue.service import CatalogueService

from flow_report import FlowReport

MISSING_TRACK_URI = "spotify:track:0000000000000000000000"
ALBUM_LINK = "https://open.spotify.com/album/2noRn2Aes5aoNVsU6iWThc"


async def run_missing_flow(catalogue: CatalogueService, *, report: FlowReport) -> None:
    try:
        await catalogue.fetch_track(MISSING_TRACK_URI)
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
