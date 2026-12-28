from collections.abc import Sequence
from typing import Literal
import uuid

from pydantic import AliasPath, TypeAdapter

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.enums import SpotifyResourceKind
from spotify_web_player_api.library.models import LibraryEntry, LibraryPlaylist, LikedTrackEntry
from spotify_web_player_api.models import OtherItem, Page, UserReference


class LibraryService:
    """Your own profile, playlists and liked tracks. Spotify can take a few seconds to show a change you just made."""

    def __init__(self, *, spotify_client: SpotifyClient) -> None:
        spotify_client.require_session_cookie()
        self.spotify_client = spotify_client

    async def fetch_profile(self) -> UserReference:
        return await self.spotify_client.send_query(
            "profileAttributes",
            variables={},
            path=AliasPath("me", "profile"),
            value_type=TypeAdapter(UserReference),
        )

    async def fetch_playlists(self) -> list[LibraryPlaylist]:
        """The playlists you made and the ones you follow. `can_edit_items` tells them apart, folders are left out."""
        entries = await self.spotify_client.fetch_pages(
            "libraryV3",
            variables={
                "limit": 100,
                "filters": ["Playlists"],
                "order": None,
                "textFilter": "",
                "features": [],
                "folderUri": None,
                "flatten": True,
                "expandedFolders": [],
                "includeFoldersWhenFlattening": False,
            },
            path=AliasPath("me", "libraryV3"),
            page_type=TypeAdapter(Page[LibraryEntry]),
        )
        playlists: list[LibraryPlaylist] = []
        for entry in entries:
            match entry.content:
                case LibraryPlaylist() as playlist:
                    playlists.append(playlist)
                case OtherItem(typename="Playlist"):
                    raise ValueError("A playlist in this library no longer matches LibraryPlaylist")
        return playlists

    async def fetch_liked_tracks(self, *, maximum_count: int | None = None) -> list[LikedTrackEntry]:
        entries = await self.spotify_client.fetch_pages(
            "fetchLibraryTracks",
            variables={"limit": 100},
            path=AliasPath("me", "library", "tracks"),
            page_type=TypeAdapter(Page[LikedTrackEntry]),
            maximum_count=maximum_count,
        )
        if any(entry.content == OtherItem(typename="Track") for entry in entries):
            raise ValueError("A liked track no longer matches LikedTrack")
        return entries

    async def has_liked_track(self, reference: str) -> bool:
        return await self.spotify_client.send_query(
            "areEntitiesInLibrary",
            variables={"uris": [self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.TRACK])]},
            path=AliasPath("lookup", 0, "data", "saved"),
            value_type=TypeAdapter(bool),
        )

    async def add_liked_tracks(self, references: Sequence[str]) -> None:
        await self.spotify_client.send_query(
            "addToLibrary",
            variables={
                "libraryItemUris": [
                    self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.TRACK])
                    for reference in references
                ],
                "interactionId": str(uuid.uuid4()),
            },
            path=AliasPath("addLibraryItems", "__typename"),
            value_type=TypeAdapter(Literal["AddLibraryItemsResponse"]),
        )

    async def remove_liked_tracks(self, references: Sequence[str]) -> None:
        await self.spotify_client.send_query(
            "removeFromLibrary",
            variables={
                "libraryItemUris": [
                    self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.TRACK])
                    for reference in references
                ]
            },
            path=AliasPath("removeLibraryItems", "__typename"),
            value_type=TypeAdapter(Literal["RemoveLibraryItemsResponse"]),
        )
