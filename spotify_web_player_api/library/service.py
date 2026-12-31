from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import quote
import uuid

from pydantic import AliasPath, JsonValue, TypeAdapter
from pydantic_core import from_json

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.enums import SpotifyResourceKind
from spotify_web_player_api.library.models import LibraryEntry, LibraryPlaylist, LikedTrackEntry
from spotify_web_player_api.models import OtherItem, Page, UserReference


class LibraryService:
    """Your own profile, playlists and liked tracks. Spotify can take a few seconds to show a change you just made."""

    def __init__(self, *, spotify_client: SpotifyClient) -> None:
        spotify_client.require_session_cookie()
        self.spotify_client = spotify_client

    def resolve_track_uris(self, references: Sequence[str]) -> list[JsonValue]:
        if not references:
            raise ValueError("Supply at least one track")
        return [
            self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.TRACK]) for reference in references
        ]

    def build_playlist_change(self, *, name: str | None, description: str | None = None) -> dict[str, JsonValue]:
        values: dict[str, JsonValue] = {}
        if name is not None:
            if not name.strip():
                raise ValueError("A playlist name cannot be blank")
            values["name"] = name
        if description is not None:
            values["description"] = description
        if not values:
            raise ValueError("Supply a playlist name or description")
        return {
            "kind": "UPDATE_LIST_ATTRIBUTES",
            "updateListAttributes": {"newAttributes": {"values": values}},
        }

    async def send_changes(self, path: str, *, operation: dict[str, JsonValue]) -> None:
        response = await self.spotify_client.send(
            method="POST",
            url=f"https://spclient.wg.spotify.com/playlist/v2/{path}/changes",
            body={"deltas": [{"ops": [operation], "info": {"source": {"client": "WEBPLAYER"}}}]},
        )
        TypeAdapter(str).validate_python(from_json(response.content).get("revision"))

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

    async def create_playlist(self, name: str) -> str:
        """Makes a private playlist, puts it in your library and gives you its URI.

        Spotify needs a moment before the new playlist can be read, so it isn't read back here.
        """
        change = self.build_playlist_change(name=name)
        profile = await self.fetch_profile()
        response = await self.spotify_client.send(
            method="POST",
            url="https://spclient.wg.spotify.com/playlist/v2/playlist",
            body={"ops": [change]},
        )
        playlist_uri = TypeAdapter(str).validate_python(from_json(response.content).get("uri"))
        added_at_milliseconds = int(datetime.now(UTC).timestamp() * 1000)
        await self.send_changes(
            f"user/{quote(profile.username, safe='')}/rootlist",
            operation={
                "kind": "ADD",
                "add": {
                    "items": [{"uri": playlist_uri, "attributes": {"timestamp": str(added_at_milliseconds)}}],
                    "addFirst": True,
                },
            },
        )
        return playlist_uri

    async def update_playlist(self, reference: str, *, name: str | None = None, description: str | None = None) -> None:
        """Changes what you pass and leaves the rest as it is."""
        playlist_uri = self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST])
        await self.send_changes(
            f"playlist/{playlist_uri.rpartition(':')[2]}",
            operation=self.build_playlist_change(name=name, description=description),
        )

    async def delete_playlist(self, reference: str) -> None:
        """Takes the playlist out of your library, which is all that Spotify's own delete button does."""
        playlist_uri = self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST])
        profile = await self.fetch_profile()
        await self.send_changes(
            f"user/{quote(profile.username, safe='')}/rootlist",
            operation={"kind": "REM", "rem": {"items": [{"uri": playlist_uri}], "itemsAsKey": True}},
        )

    async def add_playlist_tracks(self, reference: str, *, track_references: Sequence[str]) -> None:
        await self.spotify_client.send_query(
            "addToPlaylist",
            variables={
                "playlistItemUris": self.resolve_track_uris(track_references),
                "playlistUri": self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST]),
                "newPosition": {"moveType": "BOTTOM_OF_PLAYLIST", "fromUid": None},
            },
            path=AliasPath("addItemsToPlaylist", "__typename"),
            value_type=TypeAdapter(Literal["AddItemsToPlaylistPayload"]),
        )

    async def remove_playlist_items(self, reference: str, *, uids: Sequence[str]) -> None:
        """Takes the `uid` of a playlist item, not a track URI, because one track can be in a playlist twice."""
        match uids:
            case str():
                raise ValueError("Wrap a single playlist item identifier in a list")
        if not uids or any(not uid.strip() for uid in uids):
            raise ValueError("Supply at least one playlist item identifier and leave none blank")
        await self.spotify_client.send_query(
            "removeFromPlaylist",
            variables={
                "uids": [*uids],
                "playlistUri": self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST]),
            },
            path=AliasPath("removeItemsFromPlaylist", "__typename"),
            value_type=TypeAdapter(Literal["RemoveItemsFromPlaylistPayload"]),
        )

    async def fetch_liked_tracks(self, *, maximum_count: int | None = None) -> list[LikedTrackEntry]:
        entries = await self.spotify_client.fetch_pages(
            "fetchLibraryTracks",
            variables={"limit": 100},
            path=AliasPath("me", "library", "tracks"),
            page_type=TypeAdapter(Page[LikedTrackEntry]),
            maximum_count=maximum_count,
        )
        for entry in entries:
            match entry.content:
                case OtherItem(typename="Track"):
                    raise ValueError("A liked track no longer matches LikedTrack")
        return entries

    async def has_liked_track(self, reference: str) -> bool:
        return await self.spotify_client.send_query(
            "areEntitiesInLibrary",
            variables={"uris": self.resolve_track_uris([reference])},
            path=AliasPath("lookup", 0, "data", "saved"),
            value_type=TypeAdapter(bool),
        )

    async def add_liked_tracks(self, references: Sequence[str]) -> None:
        await self.spotify_client.send_query(
            "addToLibrary",
            variables={"libraryItemUris": self.resolve_track_uris(references), "interactionId": str(uuid.uuid4())},
            path=AliasPath("addLibraryItems", "__typename"),
            value_type=TypeAdapter(Literal["AddLibraryItemsResponse"]),
        )

    async def remove_liked_tracks(self, references: Sequence[str]) -> None:
        await self.spotify_client.send_query(
            "removeFromLibrary",
            variables={"libraryItemUris": self.resolve_track_uris(references)},
            path=AliasPath("removeLibraryItems", "__typename"),
            value_type=TypeAdapter(Literal["RemoveLibraryItemsResponse"]),
        )
