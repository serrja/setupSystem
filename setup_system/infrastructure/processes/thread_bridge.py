"""Use the asyncio runner from synchronous plugin libraries on an AnyIO thread."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping
from functools import partial
from pathlib import Path
from typing import Literal, Unpack, overload

import anyio

from setup_system.sdk.configuration import defaults
from setup_system.sdk.enums.cancellation_policy import CancellationPolicy
from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.errors.process import ProcessTimeoutError
from setup_system.sdk.models.download_policy import DownloadPolicy
from setup_system.sdk.processes import (
    NativeProcess,
    ProcessChannel,
    ProcessOutput,
    ProcessRequest,
    ProcessRunner,
)
from setup_system.sdk.processes.thread import CommandOptions
from setup_system.sdk.system.download import DownloadPort


class ThreadBridge:
    def __init__(
        self,
        runner: ProcessRunner,
        environment: EnvironmentService | None,
        *,
        timeout: float = defaults.PLUGIN_TIMEOUT_SECONDS,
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
        environment = (
            (self.environment.for_process() if self.environment is not None else {})
            if env is None
            else dict(env)
        )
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

        budget = (
            max_output_bytes
            if max_output_bytes is not None
            else defaults.PROCESS_DISCARD_STDOUT_BUDGET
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
            response = await self.runner.run(
                ProcessRequest(
                    argv=tuple(argv),
                    cwd=folder,
                    env=environment,
                    stdin=None if input is None else input.encode(),
                    timeout_seconds=deadline,
                    capture=not discard_stdout,
                    capture_limit_bytes=max_output_bytes,
                    terminate_grace_seconds=termination_grace,
                ),
                on_output=collect if discard_stdout else None,
            )
        except ProcessTimeoutError as exc:
            raise subprocess.TimeoutExpired((argv[0],), deadline or 0) from exc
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
        return defaults.PROCESS_TERMINAL_TIMEOUT
