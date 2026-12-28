from typing import Annotated, Final

import typer

from spotify_web_player_api.command import SpotifyCommand
lazy from spotify_web_player_api.player.service import PlayerService

player_command_line: Final = typer.Typer(no_args_is_help=True, add_completion=False)

DeviceOption = Annotated[str | None, typer.Option(help="A device identifier from `devices`")]


@player_command_line.command("devices")
def run_devices_command(context: typer.Context) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).fetch_devices()
    )


@player_command_line.command("playback")
def run_playback_command(context: typer.Context) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).fetch_playback()
    )


@player_command_line.command("play")
def run_play_command(
    context: typer.Context, reference: Annotated[str, typer.Argument()], device_id: DeviceOption = None
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).play(reference, device_id=device_id)
    )


@player_command_line.command("pause")
def run_pause_command(context: typer.Context, device_id: DeviceOption = None) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).pause(device_id=device_id)
    )


@player_command_line.command("resume")
def run_resume_command(context: typer.Context, device_id: DeviceOption = None) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).resume(device_id=device_id)
    )


@player_command_line.command("next")
def run_next_command(context: typer.Context, device_id: DeviceOption = None) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).skip_to_next(device_id=device_id)
    )


@player_command_line.command("previous")
def run_previous_command(context: typer.Context, device_id: DeviceOption = None) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).skip_to_previous(device_id=device_id)
    )


@player_command_line.command("seek")
def run_seek_command(
    context: typer.Context,
    position_milliseconds: Annotated[int, typer.Argument(min=0)],
    device_id: DeviceOption = None,
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).seek(
            position_milliseconds, device_id=device_id
        )
    )


@player_command_line.command("volume")
def run_volume_command(
    context: typer.Context,
    volume_percent: Annotated[int, typer.Argument(min=0, max=100)],
    device_id: DeviceOption = None,
) -> None:
    context.ensure_object(SpotifyCommand).print_result(
        lambda spotify_client: PlayerService(spotify_client=spotify_client).set_volume(
            volume_percent, device_id=device_id
        )
    )
