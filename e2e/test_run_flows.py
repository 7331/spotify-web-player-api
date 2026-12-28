from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from spotify_web_player_api.catalogue.service import CatalogueService
from spotify_web_player_api.library.service import LibraryService

from run_flows import PLAYLIST_NAME, TRACK_URI, FlowReport, run_library_flow, run_playlist_editing_flow


class FlowCleanupTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.library = AsyncMock(spec=LibraryService)
        self.library.fetch_profile.return_value = SimpleNamespace(username="tester", uri="spotify:user:tester")
        self.library.fetch_playlists.return_value = [
            SimpleNamespace(
                name=f"{PLAYLIST_NAME} saved",
                uri="spotify:playlist:saved",
                owner=SimpleNamespace(username="tester"),
                can_edit_items=True,
            )
        ]
        self.library.fetch_liked_tracks.return_value = []

    async def test_only_the_playlist_created_by_this_run_is_removed_on_failure(self) -> None:
        self.library.create_playlist.return_value = "spotify:playlist:new"
        catalogue = AsyncMock(spec=CatalogueService)
        catalogue.fetch_playlist.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            await run_playlist_editing_flow(self.library, catalogue=catalogue, report=FlowReport())
        self.library.delete_playlist.assert_awaited_once_with("spotify:playlist:new")

    async def test_a_preexisting_like_is_left_alone(self) -> None:
        self.library.has_liked_track.return_value = True
        await run_library_flow(self.library, report=FlowReport())
        self.library.add_liked_tracks.assert_not_awaited()
        self.library.remove_liked_tracks.assert_not_awaited()

    async def test_a_failed_read_still_cleans_up_the_test_like(self) -> None:
        self.library.has_liked_track.side_effect = [False, TimeoutError]
        with self.assertRaises(TimeoutError):
            await run_library_flow(self.library, report=FlowReport())
        self.library.add_liked_tracks.assert_awaited_once_with([TRACK_URI])
        self.library.remove_liked_tracks.assert_awaited_once_with([TRACK_URI])
