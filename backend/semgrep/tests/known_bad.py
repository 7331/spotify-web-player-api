import asyncio
from contextlib import suppress
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from spotify_web_player_api.infrastructure.spotify_api.schemas import Image


@runtime_checkable
class ChecksAtRuntime(Protocol):
    value: int


class BuildsNothing:
    def _read_privately(self) -> None:
        return None


class UndoesOnlyOnAnException:
    async def __aexit__(self, exception_type, exception, traceback) -> None:
        if exception is not None:
            await self.undo()


async def undo_through_a_flag(claims, key) -> None:
    released = False
    try:
        await claims.write(key)
        released = True
    finally:
        if not released:
            await claims.release(key)


async def undo_without_cancellation(claims, key) -> None:
    try:
        await claims.write(key)
    except Exception:
        await claims.release(key)
        raise


def get_swallowed_text(path) -> str:
    with suppress(OSError):
        return path.read_text()
    return ""


def require_swallowed_text(path) -> str | None:
    try:
        return path.read_text()
    except OSError:
        return None


def copy_exception_text(error: Exception) -> None:
    raise ValueError(str(error))


Image(url="https://example.com").model_copy(update={"url": "other"})
Image(url="https://example.com").model_dump(exclude={"width"})
isinstance(copy_exception_text.__name__, str)
isinstance(copy_exception_text, Image)
Direction = Literal["up", "down"]


class ReadsAttributes(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AccountView(BaseModel):
    username: str


async def run_on_the_default_executor() -> None:
    await asyncio.get_running_loop().run_in_executor(None, copy_exception_text)


def name_an_abbreviation(req: object, *, cfg: object, auth: object) -> None:
    msg = "abbreviated"
    for i in range(3):
        msg = f"{msg}{i}{req}{cfg}{auth}"
    try:
        copy_exception_text(ValueError(msg))
    except ValueError as e:
        raise RuntimeError from e
