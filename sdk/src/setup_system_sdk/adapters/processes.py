"""Bounded process groups for workers, read-only probes and native tools."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from functools import partial
from io import BytesIO, TextIOWrapper
from pathlib import Path
from typing import Literal, TypedDict, Unpack, overload

import anyio
from anyio.abc import ByteReceiveStream, Process

from setup_system_sdk.adapters.redaction import StreamSanitizer, arguments
from setup_system_sdk.contracts.enums.operation import CancellationPolicy
from setup_system_sdk.ports.process import (
    MAX_OUTPUT,
    OutputSink,
    ProcessHandle,
    ProcessPort,
    ProcessResult,
    ProcessSpec,
)


class ManagedProcess:
    def __init__(self, process: Process, spec: ProcessSpec) -> None:
        self.process = process
        self.spec = spec
        self.stdin = process.stdin
        self.stdout = process.stdout
        self.stderr = process.stderr
        self._closed = False
        self._lock = anyio.Lock()

    async def cancel(self) -> None:
        with anyio.CancelScope(shield=True):
            async with self._lock:
                if self._closed:
                    return
                if self.spec.safe_boundary is not None:
                    if self.process.returncode is None:
                        with suppress(ProcessLookupError):
                            await self.spec.safe_boundary(self.process)
                else:
                    with suppress(ProcessLookupError):
                        os.killpg(self.process.pid, signal.SIGTERM)
                        await anyio.sleep(self.spec.grace)
                        os.killpg(self.process.pid, signal.SIGKILL)
                await self.process.wait()
                self._closed = True


class ProcessRunner:
    def __init__(self, capacity: int = 8) -> None:
        self.limiter = anyio.CapacityLimiter(capacity)

    @asynccontextmanager
    async def open(self, spec: ProcessSpec) -> AsyncIterator[ManagedProcess]:
        async with self.limiter:
            with anyio.CancelScope(shield=True):
                child = await anyio.open_process(
                    spec.argv,
                    cwd=spec.cwd,
                    env=spec.env,
                    stdin=spec.stdin,
                    stdout=spec.output_fd
                    if spec.output_fd is not None
                    else (subprocess.DEVNULL if spec.discard_stdout else subprocess.PIPE),
                    stderr=spec.output_fd
                    if spec.output_fd is not None
                    else (subprocess.DEVNULL if spec.discard_stderr else subprocess.PIPE),
                    start_new_session=not spec.foreground,
                    pass_fds=spec.pass_fds,
                )
            managed = ManagedProcess(child, spec)
            try:
                with anyio.fail_after(spec.timeout):
                    yield managed
            except BaseException:
                await managed.cancel()
                raise
            finally:
                with anyio.CancelScope(shield=True):
                    if child.returncode is None:
                        await managed.cancel()
                    await child.aclose()

    async def run(
        self,
        spec: ProcessSpec,
        input_data: bytes | None = None,
        *,
        cancel: anyio.Event | None = None,
        stdout_sink: OutputSink | None = None,
        stderr_sink: OutputSink | None = None,
    ) -> ProcessResult:
        """Collect bounded machine responses or concurrently drain the supplied log sinks."""
        if input_data is not None and spec.stdin != subprocess.PIPE:
            raise ValueError("Process input requires a private pipe")
        outputs = [bytearray(), bytearray()]
        oversized = False

        async def drain(stream: ByteReceiveStream, index: int, limit: int) -> None:
            nonlocal oversized
            async for chunk in stream:
                if len(outputs[index]) + len(chunk) <= limit:
                    outputs[index].extend(chunk)
                else:
                    oversized = True

        async with self.open(spec) as managed:

            async def stop() -> None:
                assert cancel is not None
                await cancel.wait()
                await managed.cancel()

            done = anyio.Event()

            async def communicate() -> None:
                # Keep draining pipes while a transaction acknowledges its safe boundary.
                with anyio.CancelScope(shield=spec.safe_boundary is not None):
                    try:
                        async with anyio.create_task_group() as group:
                            if managed.stdout:
                                if stdout_sink:
                                    group.start_soon(stdout_sink, managed.stdout)
                                else:
                                    group.start_soon(drain, managed.stdout, 0, spec.stdout_limit)
                            if managed.stderr:
                                if stderr_sink:
                                    group.start_soon(stderr_sink, managed.stderr)
                                else:
                                    group.start_soon(drain, managed.stderr, 1, spec.stderr_limit)
                            if managed.stdin:
                                with suppress(anyio.BrokenResourceError):
                                    if input_data is not None:
                                        await managed.stdin.send(input_data)
                                    await managed.stdin.aclose()
                        await managed.process.wait()
                    finally:
                        done.set()

            async with anyio.create_task_group() as monitor:
                monitor.start_soon(communicate)
                if cancel is not None:
                    monitor.start_soon(stop)
                try:
                    await done.wait()
                except BaseException:
                    await managed.cancel()
                    raise
                finally:
                    monitor.cancel_scope.cancel()
            status = await managed.process.wait()
        if oversized:
            raise subprocess.SubprocessError("Process output exceeds its limit")
        return ProcessResult(status, bytes(outputs[0]), bytes(outputs[1]))


@dataclass(frozen=True)
class ExecutionProcesses:
    """The process budget and cancellation grant for one worker request."""

    runner: ProcessPort
    query_timeout: float = 180
    terminal_timeout: float = 900
    grace: float = 5
    cancelled: anyio.Event | None = None
    mutating: bool = False
    cancellation: CancellationPolicy = CancellationPolicy.TERMINATE
    native_terminal: bool = False
    native_entrypoint: bool = False
    diagnostic_writers: anyio.CapacityLimiter = field(
        default_factory=lambda: anyio.CapacityLimiter(2), repr=False, compare=False
    )
    secrets: tuple[str, ...] = ()
    session_fields: tuple[str, ...] = ()

    def timeout(self, requested: float | None) -> float | None:
        if self.mutating:
            return requested
        return min(requested, self.query_timeout) if requested is not None else self.query_timeout

    async def _output(
        self,
        stream: ByteReceiveStream,
        spec: ProcessSpec,
        *,
        stdout: bool = False,
        machine_stderr: bytearray | None = None,
    ) -> None:
        _, argument_secrets = arguments(spec.argv)
        sanitizer = StreamSanitizer((*self.secrets, *argument_secrets))
        channel = sys.stdout if stdout and not self.native_entrypoint else sys.stderr

        def write(message: str) -> None:
            channel.write(message)
            channel.flush()

        try:
            async for block in stream:
                if machine_stderr is not None:
                    room = spec.stderr_limit - len(machine_stderr)
                    if room > 0:
                        machine_stderr.extend(block[:room])
                if message := sanitizer.feed(block):
                    await anyio.to_thread.run_sync(write, message, limiter=self.diagnostic_writers)
        finally:
            with anyio.CancelScope(shield=True):
                if message := sanitizer.feed(b"", final=True):
                    await anyio.to_thread.run_sync(write, message, limiter=self.diagnostic_writers)

    @asynccontextmanager
    async def protocol(self, spec: ProcessSpec) -> AsyncIterator[ProcessHandle]:
        """Expose framed stdin/stdout while forwarding child diagnostics on a separate stream."""
        async with anyio.create_task_group() as group:
            async with self.runner.open(spec) as child:
                if child.stderr:
                    group.start_soon(self._output, child.stderr, spec)
                yield child

    @overload
    async def command(
        self, argv: list[str], *, text: Literal[False], **options: Unpack[CommandOptions]
    ) -> subprocess.CompletedProcess[bytes]: ...

    @overload
    async def command(
        self, argv: list[str], *, text: Literal[True] = True, **options: Unpack[CommandOptions]
    ) -> subprocess.CompletedProcess[str]: ...

    async def command(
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
        text: bool = True,
        foreground: bool = False,
        output_fd: int | None = None,
        pass_fds: tuple[int, ...] = (),
        stream_output: bool = False,
        private_stdout: bool = False,
        cwd: str | Path | None = None,
        max_output_bytes: int | None = None,
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        """Run the command under the cancellation grant and budget of this request."""
        if input is not None and stdin is not None:
            raise ValueError("Select one input source")

        stop = self.cancelled
        if stop is not None and stop.is_set():
            raise RuntimeError("The operation has been cancelled")

        async def finish_transaction(process: Process) -> None:
            await process.wait()

        if (foreground or output_fd is not None or pass_fds) and not self.native_entrypoint:
            raise ValueError(
                "Inherited terminal descriptors require an installed native entrypoint"
            )
        guarded = self.cancellation is CancellationPolicy.SAFE_BOUNDARY or (
            self.native_entrypoint
            and (foreground or cancellation is CancellationPolicy.SAFE_BOUNDARY)
        )
        if cancellation is CancellationPolicy.SAFE_BOUNDARY and not guarded:
            raise ValueError("The step must confirm safe-boundary execution")
        effective_timeout = None if guarded else self.timeout(timeout)
        spec = ProcessSpec(
            tuple(argv),
            cwd=Path(cwd) if cwd else None,
            env=env,
            stdin=subprocess.PIPE
            if input is not None
            else (subprocess.DEVNULL if stdin is None else stdin),
            foreground=foreground,
            output_fd=output_fd,
            discard_stdout=private_stdout,
            pass_fds=pass_fds,
            timeout=effective_timeout,
            grace=self.grace if termination_grace is None else termination_grace,
            cancellation=CancellationPolicy.SAFE_BOUNDARY
            if guarded
            else CancellationPolicy.TERMINATE,
            safe_boundary=finish_transaction if guarded else None,
            stdout_limit=MAX_OUTPUT if max_output_bytes is None else max_output_bytes,
            stderr_limit=MAX_OUTPUT if max_output_bytes is None else max_output_bytes,
        )
        stderr = bytearray()
        try:
            response = await self.runner.run(
                spec,
                input.encode() if input is not None else None,
                cancel=stop,
                stdout_sink=partial(self._output, spec=spec, stdout=True)
                if stream_output
                else None,
                stderr_sink=partial(self._output, spec=spec, machine_stderr=stderr),
            )
        except TimeoutError as error:
            raise subprocess.TimeoutExpired(
                argv, effective_timeout or 0, stderr=bytes(stderr)
            ) from error
        result: subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]
        if text:
            result = subprocess.CompletedProcess(
                argv,
                response.returncode,
                _text(response.stdout),
                bytes(stderr).decode(errors="replace"),
            )
        else:
            result = subprocess.CompletedProcess(
                argv, response.returncode, response.stdout, bytes(stderr)
            )
        if check:
            result.check_returncode()
        return result


def _text(data: bytes) -> str:
    with TextIOWrapper(BytesIO(data)) as stream:
        return stream.read()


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
