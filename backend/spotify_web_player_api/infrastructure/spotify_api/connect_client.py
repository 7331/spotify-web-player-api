import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import secrets

import httpx
from pydantic import ValidationError
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from spotify_web_player_api.infrastructure.spotify_api.auth import WebPlayerAuthenticator, build_authorization_headers
from spotify_web_player_api.infrastructure.spotify_api.enums import PlayerCommandEndpoint
from spotify_web_player_api.infrastructure.spotify_api.errors import SpotifyApiConnectionError
from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    MAXIMUM_DEVICE_VOLUME,
    ConnectCluster,
    ConnectObserverRequest,
    DealerConnectionMessage,
    PlayCommandRequest,
    PlayerCommandEnvelopeRequest,
    PlayerCommandLoggingRequest,
    PlayerCommandRequest,
    PlayerCommandResponse,
    PlayerContextRequest,
    SeekCommandRequest,
    VolumeRequest,
    parse_response,
    require_successful_response,
)
from spotify_web_player_api.infrastructure.spotify_api.types import ConnectConnection

DEALER_URL = "wss://dealer.spotify.com"
CONNECT_STATE_URL = "https://spclient.wg.spotify.com/connect-state/v1"
CONTROLLER_IDENTIFIER_BYTES = 20
OBSERVER_IDENTIFIER_LENGTH = 32
COMMAND_IDENTIFIER_BYTES = 16


def build_command_logging() -> PlayerCommandLoggingRequest:
    return PlayerCommandLoggingRequest(command_id=secrets.token_hex(COMMAND_IDENTIFIER_BYTES))


class SpotifyConnectClient:
    def __init__(
        self, *, http: httpx.AsyncClient, authenticator: WebPlayerAuthenticator, timeout_seconds: float
    ) -> None:
        self.http = http
        self.authenticator = authenticator
        self.timeout_seconds = timeout_seconds

    @asynccontextmanager
    async def open_connection(self) -> AsyncGenerator[ConnectConnection]:
        session = await self.authenticator.get_session(operation=None, needs_login=True)
        controller_identifier = secrets.token_hex(CONTROLLER_IDENTIFIER_BYTES)
        observer_url = f"{CONNECT_STATE_URL}/devices/hobs_{controller_identifier[:OBSERVER_IDENTIFIER_LENGTH]}"
        try:
            dealer = await connect(
                f"{DEALER_URL}/?access_token={session.credentials.access_token.get_secret_value()}",
                user_agent_header=self.http.headers["user-agent"],
                open_timeout=self.timeout_seconds,
            )
        except (WebSocketException, OSError, TimeoutError) as error:
            raise SpotifyApiConnectionError("Spotify's player connection could not be opened") from error
        async with dealer:
            try:
                async with asyncio.timeout(self.timeout_seconds):
                    greeting = DealerConnectionMessage.model_validate_json(await dealer.recv())
            except (WebSocketException, TimeoutError, ValidationError) as error:
                raise SpotifyApiConnectionError("Spotify's player connection sent no connection identifier") from error
            cluster = parse_response(
                await self.http.put(
                    observer_url,
                    content=ConnectObserverRequest().model_dump_json(),
                    headers={
                        **build_authorization_headers(session),
                        "x-spotify-connection-id": greeting.connection_id,
                    },
                ),
                model=ConnectCluster,
            )
            try:
                yield ConnectConnection(controller_identifier=controller_identifier, cluster=cluster)
            finally:
                await self.http.delete(observer_url, headers=build_authorization_headers(session))

    async def send_command(
        self, command: PlayerCommandRequest, *, connection: ConnectConnection, device_id: str
    ) -> None:
        response = await self.authenticator.send_authorized(
            lambda session: self.http.post(
                f"{CONNECT_STATE_URL}/player/command/from/{connection.controller_identifier}/to/{device_id}",
                content=PlayerCommandEnvelopeRequest(command=command).model_dump_json(),
                headers=build_authorization_headers(session),
            ),
            operation=None,
            needs_login=True,
        )
        parse_response(response, model=PlayerCommandResponse)

    async def play(self, context_uri: str, *, connection: ConnectConnection, device_id: str) -> None:
        await self.send_command(
            PlayCommandRequest(
                endpoint=PlayerCommandEndpoint.PLAY,
                logging_parameters=build_command_logging(),
                context=PlayerContextRequest(uri=context_uri, url=f"context://{context_uri}"),
            ),
            connection=connection,
            device_id=device_id,
        )

    async def send_simple_command(
        self, endpoint: PlayerCommandEndpoint, *, connection: ConnectConnection, device_id: str
    ) -> None:
        await self.send_command(
            PlayerCommandRequest(endpoint=endpoint, logging_parameters=build_command_logging()),
            connection=connection,
            device_id=device_id,
        )

    async def seek_to(self, position_milliseconds: int, *, connection: ConnectConnection, device_id: str) -> None:
        await self.send_command(
            SeekCommandRequest(
                endpoint=PlayerCommandEndpoint.SEEK_TO,
                logging_parameters=build_command_logging(),
                value=position_milliseconds,
                position=position_milliseconds,
            ),
            connection=connection,
            device_id=device_id,
        )

    async def set_volume(self, volume_percent: int, *, connection: ConnectConnection, device_id: str) -> None:
        response = await self.authenticator.send_authorized(
            lambda session: self.http.put(
                f"{CONNECT_STATE_URL}/connect/volume/from/{connection.controller_identifier}/to/{device_id}",
                content=VolumeRequest(volume=round(volume_percent * MAXIMUM_DEVICE_VOLUME / 100)).model_dump_json(),
                headers=build_authorization_headers(session),
            ),
            operation=None,
            needs_login=True,
        )
        require_successful_response(response)
