import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
import secrets

import httpx
from pydantic import AliasPath, JsonValue, TypeAdapter
from pydantic_core import from_json
from websockets.asyncio.client import connect

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.enums import SpotifyResourceKind
from spotify_web_player_api.player.models import ConnectCluster, ConnectDevice, Playback


class PlayerService:
    """A remote control for the Spotify apps and speakers you have online. It never plays or fetches audio itself.

    Every call connects, does one thing and disconnects, which takes about half a second.
    """

    def __init__(self, *, spotify_client: SpotifyClient) -> None:
        spotify_client.require_session_cookie()
        self.spotify_client = spotify_client

    @asynccontextmanager
    async def open_connection(self, controller_id: str) -> AsyncGenerator[ConnectCluster]:
        """Spotify only shows your devices to another device, so this joins as a hidden one that can't play."""
        session = await self.spotify_client.authenticator.fetch_session()
        timeout_seconds = self.spotify_client.httpx_client.timeout.read
        async with connect(
            f"wss://dealer.spotify.com/?access_token={session.access_token.get_secret_value()}",
            user_agent_header=self.spotify_client.httpx_client.headers["user-agent"],
            open_timeout=timeout_seconds,
        ) as dealer:
            async with asyncio.timeout(timeout_seconds):
                greeting = from_json(await dealer.recv())
            device_url = f"https://spclient.wg.spotify.com/connect-state/v1/devices/hobs_{controller_id[:32]}"
            response = await self.spotify_client.send(
                method="PUT",
                url=device_url,
                body={
                    "member_type": "CONNECT_STATE",
                    "device": {
                        "device_info": {
                            "capabilities": {"can_be_player": False, "hidden": True, "needs_full_player_state": True}
                        }
                    },
                },
                connection_id=TypeAdapter(str).validate_python(
                    AliasPath("headers", "Spotify-Connection-Id").search_dict_for_path(greeting)
                ),
            )
            try:
                yield ConnectCluster.model_validate_json(response.content)
            finally:
                # Your command already went through, so it doesn't matter when the hidden device can't be removed.
                with suppress(httpx.HTTPError):
                    await self.spotify_client.send(method="DELETE", url=device_url)

    def choose_device_id(self, cluster: ConnectCluster, *, device_id: str | None) -> str:
        """The device you name, or else the one that is playing, or else the only one that can play."""
        if device_id is None:
            device_id = cluster.active_device_id
        if device_id is not None:
            if device_id not in cluster.devices:
                raise LookupError("No device with this identifier is online")
            return device_id
        match [device.device_id for device in cluster.devices.values() if device.can_play]:
            case [only_device_id]:
                return only_device_id
            case _:
                raise LookupError("No device is playing; name one of the online devices")

    async def send_to_device(
        self, path: str, *, method: str, device_id: str | None, body: dict[str, JsonValue]
    ) -> httpx.Response:
        controller_id = secrets.token_hex(20)
        async with self.open_connection(controller_id) as cluster:
            target_id = self.choose_device_id(cluster, device_id=device_id)
            return await self.spotify_client.send(
                method=method,
                url=f"https://spclient.wg.spotify.com/connect-state/v1/{path}/from/{controller_id}/to/{target_id}",
                body=body,
            )

    async def send_command(self, endpoint: str, *, device_id: str | None, **options: JsonValue) -> None:
        logging_parameters: JsonValue = {
            "page_instance_ids": [],
            "interaction_ids": [],
            "command_id": secrets.token_hex(16),
        }
        response = await self.send_to_device(
            "player/command",
            method="POST",
            device_id=device_id,
            body={"command": {"endpoint": endpoint, "logging_params": logging_parameters, **options}},
        )
        TypeAdapter(str).validate_python(from_json(response.content).get("ack_id"))

    async def fetch_devices(self) -> list[ConnectDevice]:
        async with self.open_connection(secrets.token_hex(20)) as cluster:
            return list(cluster.devices.values())

    async def fetch_playback(self) -> Playback | None:
        """What is playing and where, or None when nothing is."""
        async with self.open_connection(secrets.token_hex(20)) as cluster:
            if (
                cluster.active_device_id is None
                or cluster.player_state is None
                or (device := cluster.devices.get(cluster.active_device_id)) is None
            ):
                return None
            return Playback(device=device, state=cluster.player_state)

    async def play(self, reference: str, *, device_id: str | None = None) -> None:
        """Returns once Spotify took the command. A browser tab nobody has clicked in takes it and stays silent."""
        uri = self.spotify_client.resolve_uri(reference, kinds=list(SpotifyResourceKind))
        await self.send_command(
            "play",
            device_id=device_id,
            context={"uri": uri, "url": f"context://{uri}", "metadata": {}},
            play_origin={"feature_identifier": "harmony", "referrer_identifier": "your_library"},
            options={"initially_paused": False, "seek_to": 0},
        )

    async def pause(self, *, device_id: str | None = None) -> None:
        await self.send_command("pause", device_id=device_id)

    async def resume(self, *, device_id: str | None = None) -> None:
        await self.send_command("resume", device_id=device_id)

    async def skip_to_next(self, *, device_id: str | None = None) -> None:
        await self.send_command("skip_next", device_id=device_id)

    async def skip_to_previous(self, *, device_id: str | None = None) -> None:
        await self.send_command("skip_prev", device_id=device_id)

    async def seek(self, position_milliseconds: int, *, device_id: str | None = None) -> None:
        if position_milliseconds < 0:
            raise ValueError("A playback position cannot be negative")
        await self.send_command(
            "seek_to",
            device_id=device_id,
            value=position_milliseconds,
            position=position_milliseconds,
            relative="beginning",
        )

    async def set_volume(self, volume_percent: int, *, device_id: str | None = None) -> None:
        if not 0 <= volume_percent <= 100:
            raise ValueError("Volume must be between 0 and 100 percent")
        await self.send_to_device(
            "connect/volume",
            method="PUT",
            device_id=device_id,
            body={"volume": round(volume_percent * 65535 / 100)},
        )
