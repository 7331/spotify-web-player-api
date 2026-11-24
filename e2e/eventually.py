import asyncio
from collections.abc import Awaitable, Callable

ATTEMPT_COUNT = 15
ATTEMPT_PAUSE_SECONDS = 1


async def read_until[ValueT](read: Callable[[], Awaitable[ValueT]], *, accepts: Callable[[ValueT], bool]) -> ValueT:
    for _ in range(ATTEMPT_COUNT - 1):
        value = await read()
        if accepts(value):
            return value
        await asyncio.sleep(ATTEMPT_PAUSE_SECONDS)
    return await read()
