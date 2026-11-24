from pydantic import BaseModel, ConfigDict

from spotify_web_player_api.infrastructure.spotify_api.schemas import ConnectDevice, ConnectPlayerState


class Playback(BaseModel):
    model_config = ConfigDict(frozen=True)

    device: ConnectDevice
    state: ConnectPlayerState
