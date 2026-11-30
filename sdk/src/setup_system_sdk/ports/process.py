"""Process contracts for bounded machine responses, diagnostic streams and cancellation."""

import math
import subprocess
from collections.abc import Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import anyio
from anyio.abc import ByteReceiveStream, ByteSendStream, Process

from setup_system_sdk.contracts.enums.operation import CancellationPolicy

MAX_OUTPUT = 1024 * 1024


@dataclass(frozen=True)
class ProcessSpec:
    argv: tuple[str, ...]
    cwd: Path | None = None
    env: Mapping[str, str] | None = None
    stdin: int | None = subprocess.DEVNULL
    pass_fds: tuple[int, ...] = ()
    timeout: float | None = 180
    stdout_limit: int = MAX_OUTPUT
    stderr_limit: int = MAX_OUTPUT
    foreground: bool = False
    output_fd: int | None = None
    discard_stdout: bool = False
    discard_stderr: bool = False
    grace: float = 1
    cancellation: CancellationPolicy = CancellationPolicy.TERMINATE
    safe_boundary: Callable[[Process], Awaitable[None]] | None = None

    def __post_init__(self) -> None:
        if self.foreground and self.safe_boundary is None:
            raise ValueError("A foreground transaction requires a safe cancellation boundary")
        if not self.argv or not self.argv[0]:
            raise ValueError("A process requires an executable")
        if self.timeout is not None and (not math.isfinite(self.timeout) or self.timeout <= 0):
            raise ValueError("A process requires a finite positive timeout")
        if min(self.stdout_limit, self.stderr_limit, self.grace) < 0 or not math.isfinite(
            self.grace
        ):
            raise ValueError("Invalid output or termination limit")
        if (self.cancellation is CancellationPolicy.SAFE_BOUNDARY) != (
            self.safe_boundary is not None
        ):
            raise ValueError("A safe boundary requires its cancellation handler")


@dataclass(frozen=True)
class ProcessResult:
    returncode: int
    stdout: bytes
    stderr: bytes


type OutputSink = Callable[[ByteReceiveStream], Awaitable[None]]


class ProcessHandle(Protocol):
    @property
    def process(self) -> Process: ...
    @property
    def stdin(self) -> ByteSendStream | None: ...
    @property
    def stdout(self) -> ByteReceiveStream | None: ...
    @property
    def stderr(self) -> ByteReceiveStream | None: ...
    async def cancel(self) -> None: ...


class ProcessPort(Protocol):
    def open(self, spec: ProcessSpec) -> AbstractAsyncContextManager[ProcessHandle]: ...
    async def run(
        self,
        spec: ProcessSpec,
        input_data: bytes | None = None,
        *,
        cancel: anyio.Event | None = None,
        stdout_sink: OutputSink | None = None,
        stderr_sink: OutputSink | None = None,
    ) -> ProcessResult: ...
