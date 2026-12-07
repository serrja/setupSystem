"""Use the asyncio runner from synchronous plugin libraries on an AnyIO thread."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import Literal, Protocol, TypedDict, Unpack, overload

import anyio

from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.processes import (
    AsyncProcessRunner,
    ProcessChannel,
    ProcessOutput,
    ProcessRequest,
)
from setup_system.sdk.processes.errors import ProcessLaunchError, ProcessTimeoutError
from setup_system.sdk.processes.models import CancellationPolicy, ProcessSettings
from setup_system.sdk.system.download import DownloadPolicy, DownloadPort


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


class ThreadIO:
    def __init__(
        self,
        runner: AsyncProcessRunner,
        environment: EnvironmentService,
        *,
        timeout: float = 30,
        terminal: bool = False,
        downloads: DownloadPort | None = None,
        native: NativeProcess | None = None,
    ) -> None:
        self.runner = runner
        self.environment = environment
        self.timeout = timeout
        self.terminal = terminal
        self.downloads = downloads
        self.native = native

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
        raw = anyio.from_thread.run(partial(self.run, argv, **options))
        if not text:
            return raw
        return subprocess.CompletedProcess(
            raw.args,
            raw.returncode,
            raw.stdout.decode(errors="replace"),
            raw.stderr.decode(errors="replace"),
        )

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
    ) -> subprocess.CompletedProcess[bytes]:
        environment = self.environment.for_process() if env is None else dict(env)
        folder = None if cwd is None else Path(cwd)
        if foreground or output_fd is not None or pass_fds:
            if self.native is None or input is not None:
                raise ValueError("This call needs an authorized native process capability")
            status = await self.native.inherited(
                argv,
                cwd=folder,
                env=environment,
                stdin=stdin,
                output_fd=output_fd,
                pass_fds=pass_fds,
            )
            result = subprocess.CompletedProcess(argv, status, b"", b"")
            if check:
                result.check_returncode()
            return result
        if stdin not in (None, subprocess.DEVNULL, subprocess.PIPE):
            raise ValueError("A native process capability is required for inherited input")

        budget = max_output_bytes if max_output_bytes is not None else 8 * 1024 * 1024
        runner = self.runner
        if max_output_bytes is not None or termination_grace is not None:
            runner = AsyncProcessRunner(
                ProcessSettings(
                    capture_limit_bytes=budget,
                    terminate_grace_seconds=2.0 if termination_grace is None else termination_grace,
                )
            )
        deadline = (
            None
            if cancellation is CancellationPolicy.SAFE_BOUNDARY
            else (self.timeout if timeout is None else timeout)
        )
        captured = bytearray()

        async def collect(output: ProcessOutput) -> None:
            if output.channel is ProcessChannel.STDERR:
                if len(captured) + len(output.chunk) > budget:
                    raise ValueError("Command stderr exceeds its capture limit")
                captured.extend(output.chunk)

        discard_stdout = private_stdout or stream_output
        try:
            response = await runner.run(
                ProcessRequest(
                    argv=tuple(argv),
                    cwd=folder,
                    env=environment,
                    stdin=None if input is None else input.encode(),
                    timeout_seconds=deadline,
                    capture=not discard_stdout,
                ),
                on_output=collect if discard_stdout else None,
            )
        except ProcessTimeoutError as exc:
            raise subprocess.TimeoutExpired((argv[0],), deadline or 0) from exc
        except ProcessLaunchError as exc:
            if isinstance(exc.__cause__, OSError):
                raise exc.__cause__ from None
            raise
        result = subprocess.CompletedProcess(
            argv,
            response.returncode,
            b"" if response.stdout is None else response.stdout,
            bytes(captured) if response.stderr is None else response.stderr,
        )
        if check and result.returncode:
            raise subprocess.CalledProcessError(
                result.returncode, (argv[0],), output=result.stdout, stderr=result.stderr
            )
        return result

    def download(self, url: str, policy: DownloadPolicy) -> bytes:
        if self.downloads is None:
            raise ValueError("This operation has no download service")
        return anyio.from_thread.run(self.downloads.read, url, policy)

    @property
    def terminal_timeout(self) -> float:
        if not self.terminal:
            raise ValueError("Native terminal access requires a confirmed action")
        return 600


async def run_native[T](
    function: Callable[[ThreadIO], T],
    native: NativeProcess | None = None,
    downloads: DownloadPort | None = None,
) -> T:
    """Compose the common services for a standalone, package-owned executable."""
    from setup_system.sdk.paths import PathService

    snapshot = EnvironmentService.snapshot_current()
    user, _ = PathService().resolve_current(snapshot)
    return await anyio.to_thread.run_sync(
        function,
        ThreadIO(
            AsyncProcessRunner(),
            EnvironmentService(snapshot, user),
            downloads=downloads,
            native=native,
        ),
    )
