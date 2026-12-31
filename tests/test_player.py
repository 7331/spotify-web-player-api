from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import override
from unittest import IsolatedAsyncioTestCase
from unittest.mock import create_autospec

import httpx

from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.player.models import ConnectCluster, ConnectDevice, ConnectPlayerState
from spotify_web_player_api.player.service import PlayerService


class LocalPlayer(PlayerService):
    """Provide one online speaker without opening a connection."""

    @override
    @asynccontextmanager
    async def open_connection(self, controller_id: str) -> AsyncGenerator[ConnectCluster]:
        yield ConnectCluster(
            devices={"speaker": ConnectDevice(device_id="speaker", name="Desk", device_type="speaker", can_play=True)}
        )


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
