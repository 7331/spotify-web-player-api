from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from pydantic import BaseModel, ConfigDict, SecretStr

from spotify_web_player_api.infrastructure.spotify_api.client import SpotifyApiClient
from spotify_web_player_api.infrastructure.spotify_api.connect_client import SpotifyConnectClient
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


@asynccontextmanager
async def open_spotify_services(
    *, session_cookie: SecretStr | None = None, language: str = "en", timeout_seconds: float = 30.0
) -> AsyncGenerator[SpotifyServices]:
    async with SpotifyApiClient.open(
        session_cookie=session_cookie, language=language, timeout_seconds=timeout_seconds
    ) as spotify_api:
        yield SpotifyServices(
            catalogue=CatalogueService(spotify_api=spotify_api),
            library=LibraryService(spotify_api=spotify_api),
            playlists=PlaylistService(spotify_api=spotify_api),
            player=PlayerService(
                spotify_connect=SpotifyConnectClient(
                    http_client=spotify_api.http_client,
                    authenticator=spotify_api.authenticator,
                    timeout_seconds=timeout_seconds,
                )
            ),
        )
