from collections.abc import Awaitable, Callable
import re
from typing import Final

from spotify_web_player_api.infrastructure.spotify_api.client import SpotifyApiClient
from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    AlbumDetails,
    AlbumTrack,
    ArtistDetails,
    Page,
    PlaylistDetails,
    PlaylistItem,
    SpotifyApiError,
    SpotifyApiResponseError,
    TrackContributor,
    TrackDetails,
)
from spotify_web_player_api.spotify.catalogue.schemas import SearchResults, SpotifyResourceKind

BARE_IDENTIFIER: Final[re.Pattern[str]] = re.compile(r"[0-9A-Za-z]{22}")
KIND_AND_IDENTIFIER: Final[re.Pattern[str]] = re.compile(
    r"(?:^|[:/])(?P<kind>[a-z]+)[:/](?P<identifier>[0-9A-Za-z]{22})(?:[/?#]|$)"
)
PAGE_SIZE: Final[int] = 100


class InvalidSpotifyReferenceError(SpotifyApiError):
    pass


class CatalogueService:
    def __init__(self, *, spotify_api: SpotifyApiClient) -> None:
        self.spotify_api = spotify_api

    @staticmethod
    def resolve_resource_uri(reference: str, *, kind: SpotifyResourceKind) -> str:
        stripped_reference = reference.strip()
        if BARE_IDENTIFIER.fullmatch(stripped_reference) is not None:
            return f"spotify:{kind}:{stripped_reference}"
        kind_and_identifier = KIND_AND_IDENTIFIER.search(stripped_reference)
        if kind_and_identifier is None or kind_and_identifier["kind"] != kind:
            raise InvalidSpotifyReferenceError(f"Not a Spotify {kind} link, URI or identifier")
        return f"spotify:{kind}:{kind_and_identifier['identifier']}"

    @staticmethod
    def resolve_playable_uri(reference: str) -> str:
        stripped_reference = reference.strip()
        if BARE_IDENTIFIER.fullmatch(stripped_reference) is not None:
            return f"spotify:{SpotifyResourceKind.TRACK}:{stripped_reference}"
        kind_and_identifier = KIND_AND_IDENTIFIER.search(stripped_reference)
        if kind_and_identifier is None or kind_and_identifier["kind"] not in SpotifyResourceKind:
            raise InvalidSpotifyReferenceError("Not a Spotify track, album, artist or playlist link or URI")
        return f"spotify:{kind_and_identifier['kind']}:{kind_and_identifier['identifier']}"

    @staticmethod
    async def collect_pages[ItemT](
        fetch_page: Callable[[int], Awaitable[Page[ItemT]]], *, maximum_count: int | None
    ) -> list[ItemT]:
        items: list[ItemT] = []
        while True:
            page = await fetch_page(len(items))
            items.extend(page.items)
            wanted_count = page.total_count if maximum_count is None else min(maximum_count, page.total_count)
            if len(items) >= wanted_count:
                return items[:wanted_count]
            if not page.items:
                raise SpotifyApiResponseError(
                    f"Spotify stopped paging at {len(items)} of {page.total_count} items; the list is incomplete"
                )

    async def search(self, query: str, *, limit: int = 10) -> SearchResults:
        data = await self.spotify_api.search_desktop(query, offset=0, limit=limit)
        return SearchResults(
            tracks=tuple(entry.item.data for entry in data.tracks.items if entry.item.data is not None),
            albums=tuple(entry.data for entry in data.albums.items if entry.data is not None),
            artists=tuple(entry.data for entry in data.artists.items if entry.data is not None),
            playlists=tuple(entry.data for entry in data.playlists.items if entry.data is not None),
        )

    async def get_track(self, reference: str) -> TrackDetails:
        return await self.spotify_api.get_track(self.resolve_resource_uri(reference, kind=SpotifyResourceKind.TRACK))

    async def get_album(self, reference: str) -> AlbumDetails:
        return await self.spotify_api.get_album(self.resolve_resource_uri(reference, kind=SpotifyResourceKind.ALBUM))

    async def list_album_tracks(self, reference: str) -> list[AlbumTrack]:
        uri = self.resolve_resource_uri(reference, kind=SpotifyResourceKind.ALBUM)
        entries = await self.collect_pages(
            lambda offset: self.spotify_api.query_album_tracks(uri, offset=offset, limit=PAGE_SIZE),
            maximum_count=None,
        )
        return [entry.track for entry in entries]

    async def get_artist(self, reference: str) -> ArtistDetails:
        return await self.spotify_api.query_artist_overview(
            self.resolve_resource_uri(reference, kind=SpotifyResourceKind.ARTIST)
        )

    async def get_playlist(self, reference: str) -> PlaylistDetails:
        return await self.spotify_api.fetch_playlist_metadata(
            self.resolve_resource_uri(reference, kind=SpotifyResourceKind.PLAYLIST)
        )

    async def list_playlist_items(self, reference: str, *, maximum_count: int | None = None) -> list[PlaylistItem]:
        uri = self.resolve_resource_uri(reference, kind=SpotifyResourceKind.PLAYLIST)
        return await self.collect_pages(
            lambda offset: self.spotify_api.fetch_playlist_contents(uri, offset=offset, limit=PAGE_SIZE),
            maximum_count=maximum_count,
        )

    async def list_track_credits(self, reference: str) -> list[TrackContributor]:
        track_credits = await self.spotify_api.query_track_credits(
            self.resolve_resource_uri(reference, kind=SpotifyResourceKind.TRACK)
        )
        return list(track_credits.contributors)
