from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import override
from unittest import IsolatedAsyncioTestCase
from unittest.mock import create_autospec

import httpx
from pydantic import ValidationError

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.player.models import ConnectCluster, ConnectDevice, ConnectPlayerState, Playback
from spotify_web_player_api.player.service import PlayerService


class LocalPlayer(PlayerService):
    """Provide one online speaker without opening a connection."""

    def __init__(self, *, spotify_client: SpotifyClient) -> None:
        super().__init__(spotify_client=spotify_client)
        self.cluster = ConnectCluster(devices={"speaker": self.build_device("speaker")})

    def build_device(self, device_id: str) -> ConnectDevice:
        return ConnectDevice(device_id=device_id, name="Desk", device_type="speaker", can_play=True)

    @override
    @asynccontextmanager
    async def open_connection(self, controller_id: str) -> AsyncGenerator[ConnectCluster]:
        yield self.cluster


class PlayerTest(IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.client = create_autospec(SpotifyClient, instance=True)
        self.client.send.return_value = httpx.Response(200, content=b'{"ack_id":"received"}')
        self.player = LocalPlayer(spotify_client=self.client)

    async def test_invalid_controls_stop_before_a_command(self) -> None:
        for volume in (-1, 101):
            with self.subTest(volume=volume), self.assertRaises(ValueError):
                await self.player.set_volume(volume)
        with self.assertRaises(ValueError):
            await self.player.seek(-1)
        self.client.send.assert_not_awaited()

    async def test_control_boundaries_keep_zero_and_full_volume(self) -> None:
        await self.player.seek(0)
        self.assertEqual(self.client.send.await_args.kwargs["body"]["command"]["position"], 0)
        for percent, volume in ((0, 0), (50, 32768), (100, 65535)):
            with self.subTest(percent=percent):
                await self.player.set_volume(percent)
                self.assertEqual(self.client.send.await_args.kwargs["body"], {"volume": volume})

    def test_an_offline_active_device_is_never_a_target(self) -> None:
        cluster = ConnectCluster(active_device_id="offline")
        with self.assertRaises(LookupError):
            self.player.choose_device_id(cluster, device_id=None)

    def test_missing_measurements_are_distinct_from_zero(self) -> None:
        device = {"device_id": "speaker", "name": "Desk", "device_type": "speaker"}
        self.assertIsNone(ConnectDevice.model_validate(device).volume)
        self.assertEqual(ConnectDevice.model_validate({**device, "volume": 0}).volume, 0)
        unknown = ConnectPlayerState.model_validate({})
        self.assertIsNone(unknown.position_milliseconds)
        self.assertIsNone(unknown.duration_milliseconds)
        zero = ConnectPlayerState.model_validate({"position_as_of_timestamp": 0, "duration": 0})
        self.assertEqual(zero.position_milliseconds, 0)
        self.assertEqual(zero.duration_milliseconds, 0)

    async def test_simple_controls_send_their_command_to_the_only_speaker(self) -> None:
        for control, endpoint in (
            (self.player.pause, "pause"),
            (self.player.resume, "resume"),
            (self.player.skip_to_next, "skip_next"),
            (self.player.skip_to_previous, "skip_prev"),
        ):
            with self.subTest(endpoint=endpoint):
                await control()
                request = self.client.send.await_args.kwargs
                self.assertEqual((request["method"], request["body"]["command"]["endpoint"]), ("POST", endpoint))
                self.assertRegex(request["url"], r"/player/command/from/[0-9a-f]{40}/to/speaker$")

    async def test_play_starts_the_reference_on_the_device_that_was_named(self) -> None:
        self.client.resolve_uri.return_value = "spotify:album:example"
        self.player.cluster.devices["kitchen"] = self.player.build_device("kitchen")
        await self.player.play("example", device_id="kitchen")
        request = self.client.send.await_args.kwargs
        self.assertTrue(request["url"].endswith("/to/kitchen"))
        self.assertEqual(request["body"]["command"]["endpoint"], "play")
        self.assertEqual(request["body"]["command"]["context"]["uri"], "spotify:album:example")

    async def test_a_command_goes_to_the_playing_device_and_never_guesses_between_idle_ones(self) -> None:
        self.player.cluster.devices["kitchen"] = self.player.build_device("kitchen")
        with self.assertRaises(LookupError):
            await self.player.pause()
        self.client.send.assert_not_awaited()
        self.player.cluster.active_device_id = "kitchen"
        await self.player.pause()
        self.assertTrue(self.client.send.await_args.kwargs["url"].endswith("/to/kitchen"))

    async def test_a_command_spotify_did_not_confirm_raises(self) -> None:
        self.client.send.return_value = httpx.Response(200, content=b"{}")
        with self.assertRaises(ValidationError):
            await self.player.resume()

    async def test_devices_and_playback_come_from_the_same_cluster(self) -> None:
        speaker = self.player.cluster.devices["speaker"]
        self.assertEqual(await self.player.fetch_devices(), [speaker])
        self.player.cluster.player_state = ConnectPlayerState(track_uri="spotify:track:example", is_playing=True)
        self.assertIsNone(await self.player.fetch_playback())
        self.player.cluster.active_device_id = "speaker"
        self.assertEqual(
            await self.player.fetch_playback(), Playback(device=speaker, state=self.player.cluster.player_state)
        )
        self.player.cluster.active_device_id = "offline"
        self.assertIsNone(await self.player.fetch_playback())
