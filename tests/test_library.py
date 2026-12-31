from typing import override
from unittest import IsolatedAsyncioTestCase
from unittest.mock import create_autospec

import httpx

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.library.models import LikedTrackEntry
from spotify_web_player_api.library.service import LibraryService
from spotify_web_player_api.models import UserReference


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
