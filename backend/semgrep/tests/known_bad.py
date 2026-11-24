import asyncio
from typing import Literal

from pydantic import BaseModel, ConfigDict

from spotify_web_player_api.infrastructure.spotify_api.schemas import Image


class BuildsNothing:
    @staticmethod
    def build_nothing() -> None:
        return None

    def _read_privately(self) -> None:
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


def name_an_abbreviation(req: object, *, cfg: object) -> None:
    msg = "abbreviated"
    for i in range(3):
        msg = f"{msg}{i}{req}{cfg}"
    try:
        copy_exception_text(ValueError(msg))
    except ValueError as e:
        raise RuntimeError from e
