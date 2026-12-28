from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import quote

from pydantic import AliasPath, JsonValue, TypeAdapter
from pydantic_core import from_json

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.enums import SpotifyResourceKind


class PlaylistService:
    """Makes and changes playlists on your account. Spotify can take a few seconds to show a change you just made."""

    def __init__(self, *, spotify_client: SpotifyClient) -> None:
        spotify_client.require_session_cookie()
        self.spotify_client = spotify_client

    async def fetch_username(self) -> str:
        return await self.spotify_client.send_query(
            "profileAttributes",
            variables={},
            path=AliasPath("me", "profile", "username"),
            value_type=TypeAdapter(str),
        )

    async def send_changes(self, path: str, *, operation: dict[str, JsonValue]) -> None:
        response = await self.spotify_client.send(
            method="POST",
            url=f"https://spclient.wg.spotify.com/playlist/v2/{path}/changes",
            body={"deltas": [{"ops": [operation], "info": {"source": {"client": "WEBPLAYER"}}}]},
        )
        TypeAdapter(str).validate_python(from_json(response.content).get("revision"))

    async def create_playlist(self, name: str) -> str:
        """Makes a private playlist, puts it in your library and gives you its URI.

        Spotify needs a moment before the new playlist can be read, so it isn't read back here.
        """
        username = await self.fetch_username()
        response = await self.spotify_client.send(
            method="POST",
            url="https://spclient.wg.spotify.com/playlist/v2/playlist",
            body={
                "ops": [
                    {
                        "kind": "UPDATE_LIST_ATTRIBUTES",
                        "updateListAttributes": {"newAttributes": {"values": {"name": name}}},
                    }
                ]
            },
        )
        playlist_uri = TypeAdapter(str).validate_python(from_json(response.content).get("uri"))
        added_at_milliseconds = int(datetime.now(UTC).timestamp() * 1000)
        await self.send_changes(
            f"user/{quote(username, safe='')}/rootlist",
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
        attributes = {"name": name, "description": description}
        await self.send_changes(
            f"playlist/{playlist_uri.rpartition(':')[2]}",
            operation={
                "kind": "UPDATE_LIST_ATTRIBUTES",
                "updateListAttributes": {
                    "newAttributes": {"values": {key: value for key, value in attributes.items() if value is not None}}
                },
            },
        )

    async def add_tracks(self, reference: str, *, track_references: Sequence[str]) -> None:
        await self.spotify_client.send_query(
            "addToPlaylist",
            variables={
                "playlistItemUris": [
                    self.spotify_client.resolve_uri(track_reference, kinds=[SpotifyResourceKind.TRACK])
                    for track_reference in track_references
                ],
                "playlistUri": self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST]),
                "newPosition": {"moveType": "BOTTOM_OF_PLAYLIST", "fromUid": None},
            },
            path=AliasPath("addItemsToPlaylist", "__typename"),
            value_type=TypeAdapter(Literal["AddItemsToPlaylistPayload"]),
        )

    async def remove_items(self, reference: str, *, uids: Sequence[str]) -> None:
        """Takes the `uid` of a playlist item, not a track URI, because one track can be in a playlist twice."""
        await self.spotify_client.send_query(
            "removeFromPlaylist",
            variables={
                "uids": [*uids],
                "playlistUri": self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST]),
            },
            path=AliasPath("removeItemsFromPlaylist", "__typename"),
            value_type=TypeAdapter(Literal["RemoveItemsFromPlaylistPayload"]),
        )

    async def delete_playlist(self, reference: str) -> None:
        """Takes the playlist out of your library, which is all that Spotify's own delete button does."""
        playlist_uri = self.spotify_client.resolve_uri(reference, kinds=[SpotifyResourceKind.PLAYLIST])
        await self.send_changes(
            f"user/{quote(await self.fetch_username(), safe='')}/rootlist",
            operation={"kind": "REM", "rem": {"items": [{"uri": playlist_uri}], "itemsAsKey": True}},
        )
