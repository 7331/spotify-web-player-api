import argparse
import asyncio
from pathlib import Path
import sys

from pydantic import SecretStr
from spotify_web_player_api import open_spotify_services

from album_flow import run_album_flow
from flow_report import FlowReport
from library_flow import run_library_flow
from player_flow import run_player_flow
from playlist_editing_flow import run_playlist_editing_flow
from playlist_flow import run_playlist_flow
from refusal_flow import run_refusal_flow
from search_flow import run_search_flow
from session_flow import run_session_flow


async def run_flows(report: FlowReport, *, session_cookie: SecretStr | None) -> None:
    async with open_spotify_services() as spotify:
        await run_search_flow(spotify.catalogue, report=report)
        await run_album_flow(spotify.catalogue, report=report)
        await run_playlist_flow(spotify.catalogue, report=report)
        await run_refusal_flow(spotify.catalogue, report=report)
    await run_session_flow(report=report)
    if session_cookie is None:
        print("SKIP signed-in flows: no --session-cookie-file", flush=True)
        return
    async with open_spotify_services(session_cookie=session_cookie) as spotify:
        await run_library_flow(spotify, report=report)
        await run_playlist_editing_flow(spotify, report=report)
        await run_player_flow(spotify, report=report)


def main() -> None:
    argument_parser = argparse.ArgumentParser(description="Run the end-to-end flows against live Spotify.")
    argument_parser.add_argument("--session-cookie-file", type=Path)
    session_cookie_file: Path | None = argument_parser.parse_args().session_cookie_file
    report = FlowReport()
    asyncio.run(
        run_flows(
            report,
            session_cookie=None if session_cookie_file is None else SecretStr(session_cookie_file.read_text().strip()),
        )
    )
    print(f"{report.passed_check_count} passed, {report.failed_check_count} failed", flush=True)
    sys.exit(0 if report.has_passed() else 1)


if __name__ == "__main__":
    main()
