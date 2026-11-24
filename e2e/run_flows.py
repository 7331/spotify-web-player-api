import asyncio
import sys

from spotify_web_player_api import CatalogueService

from album_flow import run_album_flow
from flow_report import FlowReport
from playlist_flow import run_playlist_flow
from refusal_flow import run_refusal_flow
from search_flow import run_search_flow
from session_flow import run_session_flow


async def run_flows(report: FlowReport) -> None:
    async with CatalogueService.open() as catalogue:
        await run_search_flow(catalogue, report=report)
        await run_album_flow(catalogue, report=report)
        await run_playlist_flow(catalogue, report=report)
        await run_refusal_flow(catalogue, report=report)
    await run_session_flow(report=report)


def main() -> None:
    report = FlowReport()
    asyncio.run(run_flows(report))
    print(f"{report.passed_check_count} passed, {report.failed_check_count} failed", flush=True)
    sys.exit(0 if report.has_passed() else 1)


if __name__ == "__main__":
    main()
