from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    SearchAlbum,
    SearchArtist,
    SearchPlaylist,
    SearchTrack,
)


class SpotifyResourceKind(StrEnum):
    TRACK = "track"
    ALBUM = "album"
    ARTIST = "artist"
    PLAYLIST = "playlist"


class SearchResults(BaseModel):
    model_config = ConfigDict(frozen=True)

    tracks: tuple[SearchTrack, ...]
    albums: tuple[SearchAlbum, ...]
    artists: tuple[SearchArtist, ...]
    playlists: tuple[SearchPlaylist, ...]
