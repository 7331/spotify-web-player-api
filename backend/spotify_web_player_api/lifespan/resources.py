from pydantic import BaseModel, ConfigDict

from spotify_web_player_api.spotify.catalogue.service import CatalogueService
from spotify_web_player_api.spotify.library.service import LibraryService
from spotify_web_player_api.spotify.player.service import PlayerService
from spotify_web_player_api.spotify.playlists.service import PlaylistService


class SpotifyServices(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    catalogue: CatalogueService
    library: LibraryService
    playlists: PlaylistService
    player: PlayerService
