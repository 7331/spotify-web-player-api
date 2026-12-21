import asyncio
from concurrent.futures import ThreadPoolExecutor
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from spotify_web_player_api.infrastructure.spotify_api.schemas import Image, SpotifyApiError

thread_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="known-good")


class Direction(StrEnum):
    UP = "up"
    DOWN = "down"


SingleTag = Literal["only"]
UpOnly = Literal[Direction.UP]


class AccountResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    username: str
    message_identifier: str
    request_index: int


class KeepsCollaborators:
    def __init__(self, *, thread_pool: ThreadPoolExecutor) -> None:
        self.thread_pool = thread_pool

    def __repr__(self) -> str:
        return "KeepsCollaborators"

    def read_openly(self) -> None:
        return None

    @staticmethod
    def build_nothing() -> None:
        return None


async def undo_on_any_failure(claims: KeepsCollaborators, key: str) -> None:
    try:
        claims.read_openly()
    except BaseException:
        await asyncio.shield(asyncio.sleep(0, key))
        raise


def find_text(path: ThreadPoolExecutor) -> str | None:
    try:
        return repr(path)
    except OSError:
        return None


def raise_a_safe_message(error: Exception) -> None:
    raise ValueError("the value is not valid") from error


def build_and_dump(image: Image) -> None:
    Image(url=image.url).model_dump()
    isinstance(image, SpotifyApiError)


async def run_on_a_named_executor() -> None:
    await asyncio.get_running_loop().run_in_executor(thread_pool, thread_pool.shutdown)


def spell_names_out(request: object, *, configuration: object) -> None:
    message = "whole words"
    express_response = f"{message}{request}{configuration}"
    for index in range(3):
        message = f"{express_response}{index}"
    try:
        raise_a_safe_message(ValueError(message))
    except ValueError as error:
        raise RuntimeError from error
