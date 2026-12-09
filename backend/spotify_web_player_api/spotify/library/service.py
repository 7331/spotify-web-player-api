from collections.abc import Sequence

from spotify_web_player_api.infrastructure.spotify_api.client import SpotifyApiClient
from spotify_web_player_api.infrastructure.spotify_api.schemas import LibraryPlaylist, LikedTrackEntry, UserReference
from spotify_web_player_api.spotify.catalogue.schemas import SpotifyResourceKind
from spotify_web_player_api.spotify.catalogue.service import PAGE_SIZE, CatalogueService


class LibraryService:
    def __init__(self, *, spotify_api: SpotifyApiClient) -> None:
        self.spotify_api = spotify_api

    @staticmethod
    def resolve_track_uris(references: Sequence[str]) -> list[str]:
        return [
            CatalogueService.resolve_resource_uri(reference, kind=SpotifyResourceKind.TRACK) for reference in references
        ]

    async def get_profile(self) -> UserReference:
        return await self.spotify_api.fetch_profile_attributes()

    async def list_playlists(self) -> list[LibraryPlaylist]:
        entries = await CatalogueService.collect_pages(
            lambda offset: self.spotify_api.fetch_library_playlists(offset=offset, limit=PAGE_SIZE),
            maximum_count=None,
        )
        return [entry.playlist for entry in entries if entry.playlist is not None]

    async def list_liked_tracks(self, *, maximum_count: int | None = None) -> list[LikedTrackEntry]:
        return await CatalogueService.collect_pages(
            lambda offset: self.spotify_api.fetch_library_tracks(offset=offset, limit=PAGE_SIZE),
            maximum_count=maximum_count,
        )

    async def has_liked_track(self, reference: str) -> bool:
        return all(await self.spotify_api.check_entities_in_library(self.resolve_track_uris([reference])))

    async def add_liked_tracks(self, references: Sequence[str]) -> None:
        await self.spotify_api.add_to_library(self.resolve_track_uris(references))

    async def remove_liked_tracks(self, references: Sequence[str]) -> None:
        await self.spotify_api.remove_from_library(self.resolve_track_uris(references))
