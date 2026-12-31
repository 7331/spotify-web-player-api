from typing import override
from unittest import IsolatedAsyncioTestCase
from unittest.mock import create_autospec

from pydantic import TypeAdapter, ValidationError

from spotify_web_player_api.catalogue.models import SearchReply
from spotify_web_player_api.catalogue.service import CatalogueService
from spotify_web_player_api.client import SpotifyClient
from tests.offline import OfflineTestCase

IDENTIFIER = "0" * 22
EMPTY_SECTIONS = {"albumsV2": {"items": []}, "tracksV2": {"items": []}, "playlists": {"items": []}}
ARTISTS = {"items": [{"uri": "spotify:artist:sample", "profile": {"name": "Artist"}}]}
ALBUM = {
    "uri": "spotify:album:sample",
    "name": "Album",
    "type": "ALBUM",
    "date": {"isoString": "2026-01-02T00:00:00Z", "year": 2026},
    "coverArt": {"sources": [{"url": "https://example.com/cover", "width": 300, "height": 300}]},
}
TRACK = {
    "__typename": "Track",
    "uri": "spotify:track:sample",
    "name": "Track",
    "trackNumber": 3,
    "discNumber": 1,
    "playcount": "42",
    "contentRating": {"label": "NONE"},
    "playability": {"playable": True},
    "sharingInfo": {"shareUrl": "https://example.com/track"},
    "duration": {"totalMilliseconds": 1000},
    "artists": ARTISTS,
    "albumOfTrack": ALBUM,
}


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


class CatalogueReadTest(OfflineTestCase):
    @override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.catalogue = CatalogueService(spotify_client=self.client)

    async def test_a_track_keeps_its_first_and_other_artists_apart(self) -> None:
        self.queue_replies(
            {"data": {"trackUnion": {**TRACK, "firstArtist": ARTISTS, "otherArtists": {"items": []}}}},
            operation="getTrack",
        )
        track = await self.catalogue.fetch_track(IDENTIFIER)
        self.assertEqual(self.read_variables()["uri"], f"spotify:track:{IDENTIFIER}")
        self.assertEqual((track.name, track.play_count, track.duration_milliseconds), ("Track", 42, 1000))
        self.assertEqual(([artist.name for artist in track.first_artists], track.other_artists), (["Artist"], []))
        self.assertEqual((track.album.name, track.album.cover_images[0].width), ("Album", 300))

    async def test_an_album_counts_its_tracks(self) -> None:
        album = {
            **ALBUM,
            "__typename": "Album",
            "playability": {"playable": True},
            "sharingInfo": {"shareUrl": "https://example.com/album"},
            "artists": ARTISTS,
            "tracksV2": {"totalCount": 12},
        }
        self.queue_replies({"data": {"albumUnion": album}}, operation="getAlbum")
        details = await self.catalogue.fetch_album(IDENTIFIER)
        self.assertEqual(self.read_variables()["uri"], f"spotify:album:{IDENTIFIER}")
        self.assertEqual((details.name, details.track_count, details.label), ("Album", 12, None))

    async def test_album_tracks_come_without_their_page_wrapper(self) -> None:
        self.queue_replies(
            {"data": {"albumUnion": {"tracksV2": {"items": [{"track": TRACK}], "totalCount": 1}}}},
            operation="queryAlbumTracks",
        )
        [track] = await self.catalogue.fetch_album_tracks(IDENTIFIER)
        self.assertEqual(self.read_variables()["uri"], f"spotify:album:{IDENTIFIER}")
        self.assertEqual((track.name, track.disc_number, track.track_number), ("Track", 1, 3))

    async def test_an_artist_holds_top_tracks_and_popular_releases(self) -> None:
        artist = {
            "__typename": "Artist",
            "uri": "spotify:artist:sample",
            "profile": {"name": "Artist", "biography": {"text": "Biography"}},
            "onPlatformReputationTrait": {"verification": {"isVerified": True}},
            "stats": {"followers": 5, "monthlyListeners": 7},
            "sharingInfo": {"shareUrl": "https://example.com/artist"},
            "discography": {
                "topTracks": {"items": [{"track": TRACK}]},
                "popularReleasesAlbums": {"items": [{**ALBUM, "tracks": {"totalCount": 12}}]},
            },
        }
        self.queue_replies({"data": {"artistUnion": artist}}, operation="queryArtistOverview")
        details = await self.catalogue.fetch_artist(IDENTIFIER)
        self.assertEqual(self.read_variables()["uri"], f"spotify:artist:{IDENTIFIER}")
        self.assertEqual((details.follower_count, details.monthly_listener_count, details.world_rank), (5, 7, None))
        self.assertEqual([entry.track.album_uri for entry in details.top_tracks], ["spotify:album:sample"])
        self.assertEqual([release.track_count for release in details.popular_releases], [12])

    async def test_a_playlist_names_its_owner_and_counts_its_items(self) -> None:
        playlist = {
            "__typename": "Playlist",
            "uri": "spotify:playlist:sample",
            "name": "Playlist",
            "description": "",
            "ownerV2": {"data": {"uri": "spotify:user:owner", "username": "owner"}},
            "followers": 9,
            "sharingInfo": {"shareUrl": "https://example.com/playlist"},
            "content": {"totalCount": 4},
        }
        self.queue_replies({"data": {"playlistV2": playlist}}, operation="fetchPlaylistMetadata")
        details = await self.catalogue.fetch_playlist(IDENTIFIER)
        self.assertEqual(self.read_variables()["uri"], f"spotify:playlist:{IDENTIFIER}")
        self.assertEqual((details.owner.username, details.follower_count, details.item_count), ("owner", 9, 4))
        self.assertEqual(details.cover_images, [])

    async def test_a_reply_without_data_raises(self) -> None:
        self.queue_replies({"errors": []}, operation="getTrack")
        with self.assertRaises(RuntimeError):
            await self.catalogue.fetch_track(IDENTIFIER)
