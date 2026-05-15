from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class TaskScheduler:
    def __init__(self, max_concurrent: int) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrent)

    async def run_all(
        self,
        items: list[T],
        worker: Callable[[T], Awaitable[str]],
    ) -> list[str]:
        async def guarded(item: T) -> str:
            async with self._semaphore:
                return await worker(item)

        tasks = [asyncio.create_task(guarded(item)) for item in items]
        return await asyncio.gather(*tasks, return_exceptions=False)
