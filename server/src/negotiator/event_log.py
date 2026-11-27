"""An append-only log that any number of readers can stream from the start, waiting for what comes next."""

import asyncio
from collections.abc import AsyncIterator, Callable


class EventLog[T]:
    """Single event loop only: appending wakes the readers that are waiting."""

    def __init__(self) -> None:
        self._items: list[tuple[int, T]] = []
        self._next_number = 0
        self._waiting: set[asyncio.Future[None]] = set()

    def append(self, item: T) -> None:
        self._items.append((self._next_number, item))
        self._next_number += 1
        for future in self._waiting:
            if not future.done():
                future.set_result(None)

    def clear(self) -> None:
        """Forget everything so far. Readers keep going with what is appended next."""
        self._items.clear()

    def snapshot(self) -> list[T]:
        return [item for _, item in self._items]

    async def stream(self, is_last: Callable[[T], bool] = lambda item: False) -> AsyncIterator[T]:
        """Every item from the start, then each new one. Ends after the item for which `is_last` is true."""
        seen = -1
        while True:
            pending = [(number, item) for number, item in self._items if number > seen]
            for number, item in pending:
                seen = number
                yield item
                if is_last(item):
                    return
            if not pending:
                await self._wait_for_more()

    async def _wait_for_more(self) -> None:
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._waiting.add(future)
        try:
            await future
        finally:
            self._waiting.discard(future)
