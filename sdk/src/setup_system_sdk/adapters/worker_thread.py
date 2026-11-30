"""Bind synchronous native libraries to the worker's explicit asynchronous I/O grants."""

import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Literal, Unpack, overload

import anyio

from setup_system_sdk.adapters.downloads import download_session
from setup_system_sdk.adapters.processes import CommandOptions, ExecutionProcesses, ProcessRunner
from setup_system_sdk.ports.download import DownloadPolicy, DownloadPort


@dataclass(frozen=True)
class WorkerThreadIO:
    """Use only within the bounded AnyIO thread running a native library."""

    processes: ExecutionProcesses
    downloads: DownloadPort | None = None

    @overload
    def command(
        self, argv: list[str], *, text: Literal[False], **options: Unpack[CommandOptions]
    ) -> subprocess.CompletedProcess[bytes]: ...
    @overload
    def command(
        self, argv: list[str], *, text: Literal[True] = True, **options: Unpack[CommandOptions]
    ) -> subprocess.CompletedProcess[str]: ...
    def command(
        self, argv: list[str], *, text: bool = True, **options: Unpack[CommandOptions]
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        if text:
            return anyio.from_thread.run(partial(self.processes.command, argv, **options))
        return anyio.from_thread.run(partial(self.processes.command, argv, text=False, **options))

    def download(self, url: str, policy: DownloadPolicy) -> bytes:
        if self.downloads is None:
            raise ValueError("This request has no download grant")
        return anyio.from_thread.run(self.downloads.read, url, policy)

    @property
    def terminal_timeout(self) -> float:
        if not self.processes.native_terminal:
            raise ValueError("Native terminal access requires a confirmed execute grant")
        return self.processes.terminal_timeout


async def native_call[T](function: Callable[[WorkerThreadIO], T]) -> T:
    """Compose I/O for a stand-alone native entrypoint on its event loop."""
    processes = ExecutionProcesses(ProcessRunner(), native_entrypoint=True)
    async with download_session() as downloads:
        return await anyio.to_thread.run_sync(function, WorkerThreadIO(processes, downloads))
