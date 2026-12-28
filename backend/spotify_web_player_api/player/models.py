from pydantic import AliasPath, Field

from spotify_web_player_api.models import SpotifyModel


class ConnectDevice(SpotifyModel):
    device_id: str
    name: str
    device_type: str
    can_play: bool = False
    volume: int | None = None


class ConnectPlayerState(SpotifyModel):
    track_uri: str | None = Field(default=None, validation_alias=AliasPath("track", "uri"))
    context_uri: str | None = None
    is_playing: bool = False
    is_paused: bool = False
    position_milliseconds: int | None = Field(default=None, validation_alias="position_as_of_timestamp")
    duration_milliseconds: int | None = Field(default=None, validation_alias="duration")


class ConnectCluster(SpotifyModel):
    devices: dict[str, ConnectDevice] = Field(default={})
    active_device_id: str | None = None
    player_state: ConnectPlayerState | None = None


class Playback(SpotifyModel):
    device: ConnectDevice
    state: ConnectPlayerState
