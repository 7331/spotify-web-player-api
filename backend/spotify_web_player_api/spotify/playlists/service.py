from collections.abc import Sequence

from spotify_web_player_api.infrastructure.spotify_api.client import SpotifyApiClient
from spotify_web_player_api.spotify.catalogue.enums import SpotifyResourceKind
from spotify_web_player_api.spotify.catalogue.service import resolve_resource_uri


class PlaylistService:
    def __init__(self, *, spotify_api: SpotifyApiClient) -> None:
        self.spotify_api = spotify_api

    async def create_playlist(self, name: str) -> str:
        profile = await self.spotify_api.fetch_profile_attributes()
        playlist_uri = await self.spotify_api.create_playlist(name)
        await self.spotify_api.add_playlist_to_rootlist(playlist_uri, username=profile.username)
        return playlist_uri

    async def update_playlist(self, reference: str, *, name: str | None = None, description: str | None = None) -> None:
        playlist_uri = resolve_resource_uri(reference, kind=SpotifyResourceKind.PLAYLIST)
        await self.spotify_api.update_playlist_attributes(
            playlist_uri.rpartition(":")[2], name=name, description=description
        )

    async def add_tracks(self, reference: str, *, track_references: Sequence[str]) -> None:
        await self.spotify_api.add_to_playlist(
            resolve_resource_uri(reference, kind=SpotifyResourceKind.PLAYLIST),
            item_uris=[
                resolve_resource_uri(track_reference, kind=SpotifyResourceKind.TRACK)
                for track_reference in track_references
            ],
        )

    async def remove_items(self, reference: str, *, uids: Sequence[str]) -> None:
        await self.spotify_api.remove_from_playlist(
            resolve_resource_uri(reference, kind=SpotifyResourceKind.PLAYLIST), uids=uids
        )

    async def delete_playlist(self, reference: str) -> None:
        profile = await self.spotify_api.fetch_profile_attributes()
        await self.spotify_api.remove_playlist_from_rootlist(
            resolve_resource_uri(reference, kind=SpotifyResourceKind.PLAYLIST), username=profile.username
        )
