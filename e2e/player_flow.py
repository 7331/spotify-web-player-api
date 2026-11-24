import asyncio

from spotify_web_player_api import SpotifyServices

from flow_report import FlowReport

TRACK_URI = "spotify:track:0DiWol3AO6WpXZgp0goxAV"
SETTLE_SECONDS = 4
SEEK_POSITION_MILLISECONDS = 60_000


async def run_player_flow(spotify: SpotifyServices, *, report: FlowReport) -> None:
    devices = await spotify.player.list_devices()
    report.record_check(
        "the online devices are listed",
        passed=all(device.device_id and device.name and device.device_type for device in devices),
        detail=f"{len(devices)} devices: {', '.join(device.device_type for device in devices)}",
    )
    playback_before = await spotify.player.find_playback()
    if playback_before is None:
        print("SKIP playback checks: no device is playing. Press play in a Spotify app and run again.", flush=True)
        return
    device_id = playback_before.device.device_id
    await spotify.player.play(TRACK_URI, device_id=device_id)
    await asyncio.sleep(SETTLE_SECONDS)
    playing = await spotify.player.find_playback()
    report.record_check(
        "a track starts on the device",
        passed=playing is not None and playing.state.track_uri == TRACK_URI and not playing.state.is_paused,
        detail=str(playing.state if playing is not None else None),
    )
    await spotify.player.seek(SEEK_POSITION_MILLISECONDS, device_id=device_id)
    await asyncio.sleep(SETTLE_SECONDS)
    sought = await spotify.player.find_playback()
    report.record_check(
        "the position moves",
        passed=sought is not None and sought.state.position_milliseconds >= SEEK_POSITION_MILLISECONDS,
        detail=str(sought.state.position_milliseconds if sought is not None else None),
    )
    await spotify.player.pause(device_id=device_id)
    await asyncio.sleep(SETTLE_SECONDS)
    paused = await spotify.player.find_playback()
    report.record_check(
        "the device pauses",
        passed=paused is not None and paused.state.is_paused,
        detail=str(paused.state if paused is not None else None),
    )
