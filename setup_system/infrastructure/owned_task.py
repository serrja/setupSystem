"""Keep resource cleanup alive when the waiting task is cancelled repeatedly."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine


async def run_owned[T](
    operation: Coroutine[object, object, T],
    *,
    cancel_operation: bool,
    discard_result: Callable[[T], Coroutine[object, object, None]] | None = None,
) -> T:
    owner = asyncio.create_task(operation)
    try:
        return await asyncio.shield(owner)
    except asyncio.CancelledError as cancellation:
        if cancel_operation:
            owner.cancel()
        while not owner.done():
            try:
                await asyncio.shield(owner)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not owner.cancelled() and owner.exception() is None and discard_result is not None:
            try:
                await run_owned(discard_result(owner.result()), cancel_operation=False)
            except Exception:
                cancellation.add_note("Could not discard the result of the cancelled operation.")
        raise
