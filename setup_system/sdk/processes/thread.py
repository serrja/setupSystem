"""Capabilities supplied to synchronous and asynchronous extension handlers."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Literal, Protocol, TypedDict, Unpack, overload

from setup_system.sdk.enums.cancellation_policy import CancellationPolicy
from setup_system.sdk.environment.native_files import NativeFiles
from setup_system.sdk.models.download_policy import DownloadPolicy
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.sdk.models.release_info import ReleaseInfo
from setup_system.sdk.processes.process_runner import ProcessRunner


class NativeProcess(Protocol):
    async def inherited(
        self,
        argv: list[str],
        *,
        cwd: Path | None,
        env: dict[str, str],
        stdin: int | None,
        output_fd: int | None,
        pass_fds: tuple[int, ...],
    ) -> int: ...


class CommandOptions(TypedDict, total=False):
    foreground: bool
    output_fd: int | None
    pass_fds: tuple[int, ...]
    timeout: float | None
    termination_grace: float | None
    cancellation: CancellationPolicy | None
    check: bool
    input: str | None
    env: Mapping[str, str] | None
    stdin: int | None
    stream_output: bool
    private_stdout: bool
    cwd: str | Path | None
    max_output_bytes: int | None


class ThreadIO(Protocol):
    runner: ProcessRunner
    timeout: float

    @property
    def native_files(self) -> NativeFiles: ...

    async def work[**P, T](self, fn: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> T: ...

    def describe_failure(self, error: Exception) -> ErrorReport: ...

    def release_info(self, metadata: bytes, repository: str) -> ReleaseInfo: ...

    @overload
    def command(
        self, argv: list[str], *, text: Literal[False], **options: Unpack[CommandOptions]
    ) -> subprocess.CompletedProcess[bytes]: ...

    @overload
    def command(
        self, argv: list[str], *, text: Literal[True] = True, **options: Unpack[CommandOptions]
    ) -> subprocess.CompletedProcess[str]: ...

    async def run(
        self,
        argv: list[str],
        *,
        timeout: float | None = None,
        termination_grace: float | None = None,
        cancellation: CancellationPolicy | None = None,
        check: bool = True,
        input: str | None = None,
        env: Mapping[str, str] | None = None,
        stdin: int | None = None,
        foreground: bool = False,
        output_fd: int | None = None,
        pass_fds: tuple[int, ...] = (),
        stream_output: bool = False,
        private_stdout: bool = False,
        cwd: str | Path | None = None,
        max_output_bytes: int | None = None,
    ) -> subprocess.CompletedProcess[bytes]: ...

    def download(self, url: str, policy: DownloadPolicy) -> bytes: ...
