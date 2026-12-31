from typing import override
from unittest import IsolatedAsyncioTestCase
from unittest.mock import create_autospec

import httpx
from pydantic import ValidationError
from pydantic_core import from_json

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.library.models import LikedTrackEntry
from spotify_web_player_api.library.service import LibraryService
from spotify_web_player_api.models import UserReference
from tests.offline import OfflineTestCase

IDENTIFIER = "0" * 22
TRACK_URI = f"spotify:track:{IDENTIFIER}"
PLAYLIST_URI = f"spotify:playlist:{IDENTIFIER}"
PROFILE = {"data": {"me": {"profile": {"uri": "spotify:user:a%20b", "username": "a b", "name": "Owner"}}}}


class LibraryTest(IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.client = create_autospec(SpotifyClient, instance=True)
        self.client.resolve_uri.return_value = "spotify:playlist:example"
        self.client.send_query.return_value = UserReference(username="owner", uri="spotify:user:owner")
        self.client.send.return_value = httpx.Response(
            200, content=b'{"uri":"spotify:playlist:example","revision":"1"}'
        )
        self.library = LibraryService(spotify_client=self.client)

    async def test_blank_names_and_missing_changes_stop_before_requests(self) -> None:
        with self.assertRaises(ValueError):
            await self.library.create_playlist("   ")
        with self.assertRaises(ValueError):
            await self.library.update_playlist("example", name="")
        with self.assertRaises(ValueError):
            await self.library.update_playlist("example")
        self.client.send_query.assert_not_awaited()
        self.client.send.assert_not_awaited()

    async def test_playlist_changes_keep_supplied_fields_only(self) -> None:
        self.assertEqual(await self.library.create_playlist("Road trip"), "spotify:playlist:example")
        create = self.client.send.await_args_list[0].kwargs["body"]["ops"][0]
        self.assertEqual(create["updateListAttributes"]["newAttributes"]["values"], {"name": "Road trip"})
        await self.library.update_playlist("example", description="")
        update = self.client.send.await_args.kwargs["body"]["deltas"][0]["ops"][0]
        self.assertEqual(update["updateListAttributes"]["newAttributes"]["values"], {"description": ""})

    async def test_empty_track_lists_stop_before_requests(self) -> None:
        with self.assertRaises(ValueError):
            await self.library.add_playlist_tracks("example", track_references=[])
        with self.assertRaises(ValueError):
            await self.library.add_liked_tracks([])
        with self.assertRaises(ValueError):
            await self.library.remove_liked_tracks([])
        self.client.send_query.assert_not_awaited()

    async def test_item_identifiers_must_be_a_sequence_of_whole_values(self) -> None:
        for uids in ("item", [], ["item", "  "]):
            with self.subTest(uids=uids), self.assertRaises(ValueError):
                await self.library.remove_playlist_items("example", uids=uids)
        self.client.send_query.assert_not_awaited()
        await self.library.remove_playlist_items("example", uids=("first", "second"))
        self.assertEqual(self.client.send_query.await_args.kwargs["variables"]["uids"], ["first", "second"])

    async def test_unavailable_liked_tracks_are_distinct_from_malformed_tracks(self) -> None:
        for typename in ("NotFound", "Track"):
            entry = LikedTrackEntry.model_validate(
                {
                    "addedAt": {"isoString": "2026-01-02T03:04:05Z"},
                    "track": {"_uri": "spotify:track:example", "data": {"__typename": typename}},
                }
            )
            self.client.fetch_pages.return_value = [entry]
            if typename == "Track":
                with self.assertRaisesRegex(ValueError, "LikedTrack"):
                    await self.library.fetch_liked_tracks()
            else:
                self.assertEqual(await self.library.fetch_liked_tracks(), [entry])


class LibraryRequestsTest(OfflineTestCase):
    @override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.library = LibraryService(spotify_client=self.client)

    def build_playlists(self, *entries: object) -> object:
        items = [{"addedAt": {"isoString": "2026-01-02T03:04:05Z"}, "item": {"data": entry}} for entry in entries]
        return {"data": {"me": {"libraryV3": {"items": items, "totalCount": len(items)}}}}

    async def test_the_profile_is_the_signed_in_account(self) -> None:
        self.queue_replies(PROFILE, operation="profileAttributes")
        profile = await self.library.fetch_profile()
        self.assertEqual((profile.uri, profile.username, profile.name), ("spotify:user:a%20b", "a b", "Owner"))

    async def test_playlists_leave_out_other_entries_but_not_unreadable_playlists(self) -> None:
        playlist = {
            "__typename": "Playlist",
            "uri": PLAYLIST_URI,
            "name": "Road trip",
            "description": "",
            "ownerV2": {"data": {"uri": "spotify:user:owner", "username": "owner"}},
            "currentUserCapabilities": {"canEditItems": True},
        }
        self.queue_replies(self.build_playlists(playlist, {"__typename": "NotFound"}), operation="libraryV3")
        [found] = await self.library.fetch_playlists()
        self.assertEqual((found.uri, found.can_edit_items), (PLAYLIST_URI, True))
        self.queue_replies(self.build_playlists({"__typename": "Playlist"}), operation="libraryV3")
        with self.assertRaisesRegex(ValueError, "LibraryPlaylist"):
            await self.library.fetch_playlists()

    async def test_deleting_a_playlist_takes_it_out_of_the_account_that_is_signed_in(self) -> None:
        self.queue_replies(PROFILE, {"revision": "1"}, operation="profileAttributes")
        await self.library.delete_playlist(PLAYLIST_URI)
        change = self.list_requests()[-1]
        self.assertEqual(change.method, "POST")
        self.assertEqual(change.url.raw_path, b"/playlist/v2/user/a%20b/rootlist/changes")
        self.assertEqual(
            from_json(change.content)["deltas"][0]["ops"],
            [{"kind": "REM", "rem": {"items": [{"uri": PLAYLIST_URI}], "itemsAsKey": True}}],
        )

    async def test_a_playlist_change_without_a_revision_raises(self) -> None:
        self.queue_replies(PROFILE, {}, operation="profileAttributes")
        with self.assertRaises(ValidationError):
            await self.library.delete_playlist(PLAYLIST_URI)

    async def test_tracks_are_appended_to_a_playlist(self) -> None:
        self.queue_replies(
            {"data": {"addItemsToPlaylist": {"__typename": "AddItemsToPlaylistPayload"}}}, operation="addToPlaylist"
        )
        await self.library.add_playlist_tracks(PLAYLIST_URI, track_references=[IDENTIFIER])
        variables = self.read_variables()
        self.assertEqual((variables["playlistUri"], variables["playlistItemUris"]), (PLAYLIST_URI, [TRACK_URI]))
        self.assertEqual(variables["newPosition"], {"moveType": "BOTTOM_OF_PLAYLIST", "fromUid": None})

    async def test_a_track_is_liked_or_not(self) -> None:
        for saved in (True, False):
            with self.subTest(saved=saved):
                self.queue_replies({"data": {"lookup": [{"data": {"saved": saved}}]}}, operation="areEntitiesInLibrary")
                self.assertIs(await self.library.has_liked_track(IDENTIFIER), saved)
                self.assertEqual(self.read_variables(), {"uris": [TRACK_URI]})

    async def test_likes_are_added_and_removed_only_with_a_confirmation(self) -> None:
        for change, operation, field, typename in (
            (self.library.add_liked_tracks, "addToLibrary", "addLibraryItems", "AddLibraryItemsResponse"),
            (self.library.remove_liked_tracks, "removeFromLibrary", "removeLibraryItems", "RemoveLibraryItemsResponse"),
        ):
            with self.subTest(operation=operation):
                self.queue_replies({"data": {field: {"__typename": typename}}}, operation=operation)
                await change([IDENTIFIER])
                self.assertEqual(self.read_variables()["libraryItemUris"], [TRACK_URI])
                self.queue_replies({"data": {field: {"__typename": "Error"}}}, operation=operation)
                with self.assertRaises(ValidationError):
                    await change([IDENTIFIER])
