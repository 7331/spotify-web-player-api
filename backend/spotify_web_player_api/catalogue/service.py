from pydantic import AliasPath, TypeAdapter

from spotify_web_player_api.catalogue.models import (
    AlbumDetails,
    AlbumTrack,
    AlbumTrackEntry,
    ArtistDetails,
    PlaylistDetails,
    PlaylistItem,
    SearchReply,
    SearchResults,
    TrackContributor,
    TrackDetails,
)
from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.enums import SpotifyResourceKind
from spotify_web_player_api.models import OtherItem, Page


class CatalogueService:
    """Spotify's public music data. You don't need an account for any of it."""

    def __init__(self, *, spotify_client: SpotifyClient) -> None:
        self.spotify_client = spotify_client

    async def search(self, query: str, *, limit: int = 10) -> SearchResults:
        reply = await self.spotify_client.send_query(
            "searchDesktop",
            variables={
                "searchTerm": query,
                "offset": 0,
                "limit": limit,
                "numberOfTopResults": limit,
                "includeAudiobooks": False,
                "includeArtistHasConcertsField": False,
                "includePreReleases": False,
                "includeAlbumPreReleases": False,
                "includeAuthors": False,
                "includeEpisodeContentRatingsV2": False,
                "sectionFilters": ["GENERIC"],
            },
            path=AliasPath("searchV2"),
            value_type=TypeAdapter(SearchReply),
        )
        return SearchResults(
            tracks=[entry.result for entry in reply.tracks if entry.result],
            albums=[entry.result for entry in reply.albums if entry.result],
            artists=[entry.result for entry in reply.artists if entry.result],
            playlists=[entry.result for entry in reply.playlists if entry.result],
        )

    async def fetch_resource[ResourceT](
        self, operation: str, *, uri: str, path: AliasPath, value_type: TypeAdapter[ResourceT]
    ) -> ResourceT:
        return await self.spotify_client.send_query(
            operation,
            variables={
                "uri": uri,
                "locale": "",
                "offset": 0,
                "limit": 1,
                "enableWatchFeedEntrypoint": False,
                "includeEpisodeContentRatingsV2": True,
            },
            path=path,
            value_type=value_type,
        )

    async def fetch_track(self, reference: str) -> TrackDetails:
        return await self.fetch_resource(
            "getTrack",
            uri=self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.TRACK]),
            path=AliasPath("trackUnion"),
            value_type=TypeAdapter(TrackDetails),
        )

    async def fetch_track_credits(self, reference: str) -> list[TrackContributor]:
        return await self.spotify_client.send_query(
            "queryTrackCreditsGroupedModal",
            variables={"trackUri": self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.TRACK])},
            path=AliasPath("trackUnion", "creditsTrait", "contributors", "items"),
            value_type=TypeAdapter(list[TrackContributor]),
        )

    async def fetch_album(self, reference: str) -> AlbumDetails:
        return await self.fetch_resource(
            "getAlbum",
            uri=self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.ALBUM]),
            path=AliasPath("albumUnion"),
            value_type=TypeAdapter(AlbumDetails),
        )

    async def fetch_album_tracks(self, reference: str) -> list[AlbumTrack]:
        entries = await self.spotify_client.fetch_pages(
            "queryAlbumTracks",
            variables={
                "uri": self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.ALBUM]),
                "limit": 100,
            },
            path=AliasPath("albumUnion", "tracksV2"),
            page_type=TypeAdapter(Page[AlbumTrackEntry]),
        )
        return [entry.track for entry in entries]

    async def fetch_artist(self, reference: str) -> ArtistDetails:
        return await self.spotify_client.send_query(
            "queryArtistOverview",
            variables={
                "uri": self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.ARTIST]),
                "locale": "",
                "preReleaseV2": False,
                "includeMusicVideoPreviews": False,
            },
            path=AliasPath("artistUnion"),
            value_type=TypeAdapter(ArtistDetails),
        )

    async def fetch_playlist(self, reference: str) -> PlaylistDetails:
        return await self.fetch_resource(
            "fetchPlaylistMetadata",
            uri=self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST]),
            path=AliasPath("playlistV2"),
            value_type=TypeAdapter(PlaylistDetails),
        )

    async def fetch_playlist_items(self, reference: str, *, maximum_count: int | None = None) -> list[PlaylistItem]:
        """An episode or a removed track comes back as an OtherItem, so the list keeps its length and order."""
        items = await self.spotify_client.fetch_pages(
            "fetchPlaylistContents",
            variables={
                "uri": self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST]),
                "locale": "",
                "limit": 100,
                "enableWatchFeedEntrypoint": False,
                "includeEpisodeContentRatingsV2": True,
            },
            path=AliasPath("playlistV2", "content"),
            page_type=TypeAdapter(Page[PlaylistItem]),
            maximum_count=maximum_count,
        )
        if any(item.content == OtherItem(typename="Track") for item in items):
            raise ValueError("A track in this playlist no longer matches PlaylistTrack")
        return items
