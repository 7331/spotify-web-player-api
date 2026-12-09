import asyncio
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr
from spotify_web_player_api import CatalogueService, open_spotify_services
from spotify_web_player_api.infrastructure.spotify_api.authentication import (
    WebPlayerBuild,
    WebPlayerCredentials,
    WebPlayerSession,
)

from flow_report import FlowReport

TRACK_URI = "spotify:track:0DiWol3AO6WpXZgp0goxAV"


def require_session(catalogue: CatalogueService) -> WebPlayerSession:
    session = catalogue.spotify_api.authenticator.session
    if session is None:
        raise RuntimeError("the service holds no session yet")
    return session


async def run_session_flow(*, report: FlowReport) -> None:
    async with open_spotify_services() as spotify:
        catalogue = spotify.catalogue
        async with asyncio.TaskGroup() as first_calls:
            calls = [first_calls.create_task(catalogue.get_track(TRACK_URI)) for _ in range(5)]
        report.require_check(
            "five parallel first calls share one session",
            passed=all(call.result().uri == TRACK_URI for call in calls),
            detail=f"{len(calls)} answers",
        )
        session = require_session(catalogue)
        authenticator = catalogue.spotify_api.authenticator

        authenticator.session = WebPlayerSession(
            build=session.build,
            credentials=WebPlayerCredentials(
                access_token=SecretStr("rejected"),
                client_token=session.credentials.client_token,
                expires_at=session.credentials.expires_at,
            ),
        )
        track = await catalogue.get_track(TRACK_URI)
        report.record_check(
            "a rejected access token is replaced and the call resent",
            passed=track.uri == TRACK_URI
            and require_session(catalogue).credentials.access_token != SecretStr("rejected"),
            detail=track.name,
        )

        current = require_session(catalogue)
        authenticator.session = WebPlayerSession(
            build=WebPlayerBuild(
                client_version=current.build.client_version,
                one_time_password_secret=current.build.one_time_password_secret,
                one_time_password_version=current.build.one_time_password_version,
                query_hashes=dict.fromkeys(current.build.query_hashes, "0" * 64),
                chunk_urls=current.build.chunk_urls,
            ),
            credentials=current.credentials,
        )
        track = await catalogue.get_track(TRACK_URI)
        report.record_check(
            "a stale query hash reloads the web player build and the call resent",
            passed=track.uri == TRACK_URI and require_session(catalogue).build.query_hashes["getTrack"] != "0" * 64,
            detail=track.name,
        )

        current = require_session(catalogue)
        authenticator.session = WebPlayerSession(
            build=current.build,
            credentials=WebPlayerCredentials(
                access_token=current.credentials.access_token,
                client_token=current.credentials.client_token,
                expires_at=datetime.now(UTC) + timedelta(seconds=5),
            ),
        )
        track = await catalogue.get_track(TRACK_URI)
        renewed = require_session(catalogue)
        report.record_check(
            "credentials about to expire are renewed before the call, keeping the build",
            passed=track.uri == TRACK_URI
            and renewed.credentials.expires_at >= current.credentials.expires_at
            and renewed.build is current.build,
            detail=f"expires at {renewed.credentials.expires_at}",
        )
