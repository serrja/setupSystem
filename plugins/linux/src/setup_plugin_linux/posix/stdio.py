"""Own a Linux process group for a client with a bidirectional stdio protocol."""

from __future__ import annotations

import os
import signal
import subprocess
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import anyio
from anyio.abc import Process


@asynccontextmanager
async def stdio_session(
    argv: tuple[str, ...],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: float,
) -> AsyncIterator[Process]:
    with anyio.CancelScope(shield=True):
        child = await anyio.open_process(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    try:
        with anyio.fail_after(timeout):
            yield child
    finally:
        with anyio.CancelScope(shield=True):
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGTERM)
                await anyio.sleep(0.1)
                os.killpg(child.pid, signal.SIGKILL)
            await child.aclose()
