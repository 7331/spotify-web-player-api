from collections.abc import Awaitable, Callable

from spotify_web_player_api.infrastructure.spotify_api.connect_client import SpotifyConnectClient
from spotify_web_player_api.infrastructure.spotify_api.enums import PlayerCommandEndpoint
from spotify_web_player_api.infrastructure.spotify_api.schemas import ConnectCluster, ConnectDevice
from spotify_web_player_api.infrastructure.spotify_api.types import ConnectConnection
from spotify_web_player_api.spotify.catalogue.service import resolve_playable_uri
from spotify_web_player_api.spotify.player.errors import NoPlayerDeviceError
from spotify_web_player_api.spotify.player.types import Playback


def pick_device_id(cluster: ConnectCluster, *, device_id: str | None) -> str:
    if device_id is not None:
        if device_id not in cluster.devices:
            raise NoPlayerDeviceError("No device with this identifier is online")
        return device_id
    if cluster.active_device_id is not None:
        return cluster.active_device_id
    try:
        [only_playable_device_id] = (device.device_id for device in cluster.devices.values() if device.can_play)
    except ValueError as error:
        raise NoPlayerDeviceError("No device is playing; name one of the online devices") from error
    return only_playable_device_id


class PlayerService:
    def __init__(self, *, spotify_connect: SpotifyConnectClient) -> None:
        self.spotify_connect = spotify_connect

    async def list_devices(self) -> list[ConnectDevice]:
        async with self.spotify_connect.open_connection() as connection:
            return list(connection.cluster.devices.values())

    async def find_playback(self) -> Playback | None:
        async with self.spotify_connect.open_connection() as connection:
            cluster = connection.cluster
        device = cluster.devices.get(cluster.active_device_id or "")
        if device is None or cluster.player_state is None:
            return None
        return Playback(device=device, state=cluster.player_state)

    async def send_to_device(
        self, send: Callable[[ConnectConnection, str], Awaitable[None]], *, device_id: str | None
    ) -> None:
        async with self.spotify_connect.open_connection() as connection:
            await send(connection, pick_device_id(connection.cluster, device_id=device_id))

    async def send_simple_command(self, endpoint: PlayerCommandEndpoint, *, device_id: str | None) -> None:
        await self.send_to_device(
            lambda connection, target_device_id: self.spotify_connect.send_simple_command(
                endpoint, connection=connection, device_id=target_device_id
            ),
            device_id=device_id,
        )

    async def play(self, reference: str, *, device_id: str | None = None) -> None:
        context_uri = resolve_playable_uri(reference)
        await self.send_to_device(
            lambda connection, target_device_id: self.spotify_connect.play(
                context_uri, connection=connection, device_id=target_device_id
            ),
            device_id=device_id,
        )

    async def pause(self, *, device_id: str | None = None) -> None:
        await self.send_simple_command(PlayerCommandEndpoint.PAUSE, device_id=device_id)

    async def resume(self, *, device_id: str | None = None) -> None:
        await self.send_simple_command(PlayerCommandEndpoint.RESUME, device_id=device_id)

    async def skip_to_next(self, *, device_id: str | None = None) -> None:
        await self.send_simple_command(PlayerCommandEndpoint.SKIP_NEXT, device_id=device_id)

    async def skip_to_previous(self, *, device_id: str | None = None) -> None:
        await self.send_simple_command(PlayerCommandEndpoint.SKIP_PREVIOUS, device_id=device_id)

    async def seek(self, position_milliseconds: int, *, device_id: str | None = None) -> None:
        await self.send_to_device(
            lambda connection, target_device_id: self.spotify_connect.seek_to(
                position_milliseconds, connection=connection, device_id=target_device_id
            ),
            device_id=device_id,
        )

    async def set_volume(self, volume_percent: int, *, device_id: str | None = None) -> None:
        await self.send_to_device(
            lambda connection, target_device_id: self.spotify_connect.set_volume(
                volume_percent, connection=connection, device_id=target_device_id
            ),
            device_id=device_id,
        )
