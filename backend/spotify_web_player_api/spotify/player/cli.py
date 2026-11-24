from typing import Annotated

from pydantic import TypeAdapter
import typer

from spotify_web_player_api.infrastructure.spotify_api.schemas import ConnectDevice
from spotify_web_player_api.lifespan.command import render_use_case
from spotify_web_player_api.spotify.player.types import Playback

player_command_line = typer.Typer(no_args_is_help=True, add_completion=False)

DeviceOption = Annotated[str | None, typer.Option(help="A device identifier from `devices`")]


@player_command_line.command("devices")
def render_devices(context: typer.Context) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.player.list_devices(),
        result_adapter=TypeAdapter(list[ConnectDevice]),
    )


@player_command_line.command("playback")
def render_playback(context: typer.Context) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.player.find_playback(),
        result_adapter=TypeAdapter(Playback | None),
    )


@player_command_line.command("play")
def run_play(
    context: typer.Context, reference: Annotated[str, typer.Argument()], device_id: DeviceOption = None
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.player.play(reference, device_id=device_id),
        result_adapter=TypeAdapter(None),
    )


@player_command_line.command("pause")
def run_pause(context: typer.Context, device_id: DeviceOption = None) -> None:
    render_use_case(
        context, use_case=lambda spotify: spotify.player.pause(device_id=device_id), result_adapter=TypeAdapter(None)
    )


@player_command_line.command("resume")
def run_resume(context: typer.Context, device_id: DeviceOption = None) -> None:
    render_use_case(
        context, use_case=lambda spotify: spotify.player.resume(device_id=device_id), result_adapter=TypeAdapter(None)
    )


@player_command_line.command("next")
def run_skip_to_next(context: typer.Context, device_id: DeviceOption = None) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.player.skip_to_next(device_id=device_id),
        result_adapter=TypeAdapter(None),
    )


@player_command_line.command("previous")
def run_skip_to_previous(context: typer.Context, device_id: DeviceOption = None) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.player.skip_to_previous(device_id=device_id),
        result_adapter=TypeAdapter(None),
    )


@player_command_line.command("seek")
def run_seek(
    context: typer.Context,
    position_milliseconds: Annotated[int, typer.Argument(min=0)],
    device_id: DeviceOption = None,
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.player.seek(position_milliseconds, device_id=device_id),
        result_adapter=TypeAdapter(None),
    )


@player_command_line.command("volume")
def run_volume(
    context: typer.Context,
    volume_percent: Annotated[int, typer.Argument(min=0, max=100)],
    device_id: DeviceOption = None,
) -> None:
    render_use_case(
        context,
        use_case=lambda spotify: spotify.player.set_volume(volume_percent, device_id=device_id),
        result_adapter=TypeAdapter(None),
    )
