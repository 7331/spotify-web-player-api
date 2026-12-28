import asyncio
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr
from spotify_web_player_api.authentication import WebPlayerAuthenticator
from spotify_web_player_api.catalogue.service import CatalogueService
from spotify_web_player_api.client import SpotifyClient, open_httpx_client
from spotify_web_player_api.models import WebPlayerSession

from flow_report import FlowReport

TRACK_URI = "spotify:track:0DiWol3AO6WpXZgp0goxAV"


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
