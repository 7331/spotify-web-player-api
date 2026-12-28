from unittest import IsolatedAsyncioTestCase
from unittest.mock import create_autospec

from pydantic import TypeAdapter, ValidationError

from spotify_web_player_api.catalogue.models import SearchReply
from spotify_web_player_api.catalogue.service import CatalogueService
from spotify_web_player_api.client import SpotifyClient

EMPTY_SECTIONS = {"albumsV2": {"items": []}, "tracksV2": {"items": []}, "playlists": {"items": []}}


class CatalogueTest(IsolatedAsyncioTestCase):
    async def test_invalid_search_arguments_stop_before_any_request(self) -> None:
        client = create_autospec(SpotifyClient, instance=True)
        catalogue = CatalogueService(spotify_client=client)
        for query, limit in (("  ", 5), ("artist", 0), ("artist", 51)):
            with self.subTest(query=query, limit=limit), self.assertRaises(ValueError):
                await catalogue.search(query, limit=limit)
        client.send_query.assert_not_awaited()

    async def test_search_skips_only_explicitly_unavailable_results(self) -> None:
        artist = {
            "uri": "spotify:artist:sample",
            "profile": {"name": "Artist"},
            "onPlatformReputationTrait": {"verification": {"isVerified": False}},
        }
        second_artist = {**artist, "uri": "spotify:artist:second", "profile": {"name": "Second"}}
        rows = [{"data": artist}, {"data": None}, {"item": {"data": second_artist}}, {"item": {"data": None}}]
        client = create_autospec(SpotifyClient, instance=True)
        client.send_query.return_value = TypeAdapter(SearchReply).validate_python(
            {**EMPTY_SECTIONS, "artists": {"items": rows}}
        )
        result = await CatalogueService(spotify_client=client).search("artist")
        self.assertEqual([entry.name for entry in result.artists], ["Artist", "Second"])
        self.assertFalse(result.albums or result.tracks or result.playlists)

    def test_unreadable_search_rows_raise(self) -> None:
        for malformed in ({}, {"item": {}}, {"data": {"uri": "spotify:artist:sample"}}):
            with self.subTest(row=malformed), self.assertRaises(ValidationError):
                TypeAdapter(SearchReply).validate_python({**EMPTY_SECTIONS, "artists": {"items": [malformed]}})
