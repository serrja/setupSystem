"""Acquire descriptor-bound artifacts within reviewed aggregate and per-wheel limits."""

from collections.abc import Awaitable, Callable
from pathlib import Path

import anyio
from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.operations.files.generations import bounded_file
from setup_system_sdk.ports.download import DownloadPort

from setup_system.domain.releases import ReleaseRecord, Wheel
from setup_system.infrastructure.plugins.discovery import (
    Release,
    TrustPolicy,
    fetch,
    wheel_location,
)
from setup_system.infrastructure.plugins.wheels import EXPANDED_BYTES, WHEEL_BYTES


async def fetch_artifacts(
    release: Release,
    selected: ReleaseRecord,
    policy: TrustPolicy,
    directory: Path,
    client: DownloadPort | None,
    report: Callable[[str], Awaitable[None]],
) -> None:
    limiter = anyio.CapacityLimiter(max(1, EXPANDED_BYTES // WHEEL_BYTES))
    total = 0
    completed = 0

    async def acquire(wheel: Wheel) -> None:
        nonlocal completed, total
        async with limiter:
            source = await run_sync(wheel_location, wheel, release.origin, policy)
            if isinstance(source, Path):
                content = await run_sync(bounded_file, source, WHEEL_BYTES)
            else:
                content = await fetch(source, policy, WHEEL_BYTES, client)
            total += len(content)
            if total > EXPANDED_BYTES:
                raise ValueError("Wheel closure exceeds its aggregate size limit")
            await run_sync((directory / wheel.name).write_bytes, content)
            completed += 1
            await report(f"Loading reviewed wheels: {completed}/{len(selected.wheels)}")

    await report(f"Loading reviewed wheels: 0/{len(selected.wheels)}")
    async with anyio.create_task_group() as group:
        for wheel in selected.wheels:
            group.start_soon(acquire, wheel)
