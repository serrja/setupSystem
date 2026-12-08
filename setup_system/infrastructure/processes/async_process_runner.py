"""Own one direct child, with bounded capture and cancellation-safe cleanup.

This is not a process-tree, PTY or elevation backend. Children must not leave
surviving descendants holding inherited pipes. Callbacks must cooperate with
asyncio cancellation.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import suppress

from setup_system.configuration.process_settings import ProcessSettings
from setup_system.sdk.errors import SetupError
from setup_system.sdk.errors.process import ERROR_PROCESS_STATUS_UNAVAILABLE
from setup_system.sdk.processes import (
    CaptureLimitError,
    OutputCallback,
    OutputCallbackError,
    ProcessChannel,
    ProcessFailedError,
    ProcessLaunchError,
    ProcessOutput,
    ProcessRequest,
    ProcessResult,
    ProcessTimeoutError,
)


async def _wait(process: asyncio.subprocess.Process) -> None:
    await process.wait()


class _Capture:
    def __init__(self, enabled: bool, limit: int) -> None:
        self.enabled = enabled
        self.limit = limit
        self.total = 0
        self.stdout = bytearray()
        self.stderr = bytearray()

    def append(self, channel: ProcessChannel, chunk: bytes) -> None:
        if not self.enabled:
            return
        if self.total + len(chunk) > self.limit:
            raise CaptureLimitError()
        self.total += len(chunk)
        target = self.stdout if channel is ProcessChannel.STDOUT else self.stderr
        target.extend(chunk)


class AsyncProcessRunner:
    def __init__(self, settings: ProcessSettings) -> None:
        self._settings = settings

    async def run(
        self, request: ProcessRequest, *, on_output: OutputCallback | None = None
    ) -> ProcessResult:
        # A caller can cancel repeatedly. Only this owner task receives one cancel;
        # subsequent requests cannot interrupt its cleanup or lose the spawn handle.
        owner = asyncio.create_task(self._with_timeout(request, on_output))
        try:
            return await asyncio.shield(owner)
        except asyncio.CancelledError:
            owner.cancel()
            while not owner.done():
                try:
                    await asyncio.shield(owner)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
            if not owner.cancelled():
                # Retrieve any cleanup exception rather than leaving an unobserved task.
                owner.exception()
            raise

    async def _with_timeout(
        self, request: ProcessRequest, on_output: OutputCallback | None
    ) -> ProcessResult:
        deadline = asyncio.timeout(request.timeout_seconds)
        try:
            async with deadline:
                return await self._execute(request, on_output)
        except TimeoutError as error:
            if not deadline.expired():
                raise
            raise ProcessTimeoutError() from error

    async def _execute(
        self, request: ProcessRequest, on_output: OutputCallback | None
    ) -> ProcessResult:
        started = time.monotonic()
        use_pipes = request.capture or on_output is not None
        spawn = asyncio.create_task(
            asyncio.create_subprocess_exec(
                *request.argv,
                cwd=request.cwd,
                env=None if request.env is None else dict(request.env),
                stdin=(
                    asyncio.subprocess.DEVNULL if request.stdin is None else asyncio.subprocess.PIPE
                ),
                stdout=asyncio.subprocess.PIPE if use_pipes else asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE if use_pipes else asyncio.subprocess.DEVNULL,
                limit=self._settings.reader_limit_bytes,
            )
        )
        try:
            process = await asyncio.shield(spawn)
        except asyncio.CancelledError:
            # OS creation may have succeeded before the coroutine delivered the handle.
            # This task is protected by run(), so this second await can finish safely.
            try:
                process = await spawn
            except Exception:
                raise asyncio.CancelledError from None
            await self._cleanup(process, (), request.terminate_grace_seconds)
            raise
        except (OSError, ValueError, NotImplementedError) as error:
            raise ProcessLaunchError() from error

        capture = _Capture(
            request.capture, request.capture_limit_bytes or self._settings.capture_limit_bytes
        )
        callback_lock = asyncio.Lock()
        tasks: list[asyncio.Task[None]] = []
        try:
            if process.stdout is not None:
                tasks.append(
                    asyncio.create_task(
                        self._read(
                            process.stdout, ProcessChannel.STDOUT, capture, on_output, callback_lock
                        )
                    )
                )
            if process.stderr is not None:
                tasks.append(
                    asyncio.create_task(
                        self._read(
                            process.stderr, ProcessChannel.STDERR, capture, on_output, callback_lock
                        )
                    )
                )
            if process.stdin is not None and request.stdin is not None:
                tasks.append(asyncio.create_task(self._write(process.stdin, request.stdin)))
            tasks.append(asyncio.create_task(_wait(process)))
            await asyncio.gather(*tasks)
        except BaseException:
            # Includes cancellation. Do not turn it into a successful result.
            await self._cleanup(process, tuple(tasks), request.terminate_grace_seconds)
            raise

        returncode = process.returncode
        if returncode is None:
            raise SetupError(ERROR_PROCESS_STATUS_UNAVAILABLE)
        result = ProcessResult(
            pid=process.pid,
            returncode=returncode,
            stdout=bytes(capture.stdout) if request.capture else None,
            stderr=bytes(capture.stderr) if request.capture else None,
            duration_seconds=time.monotonic() - started,
        )
        if request.check and result.returncode != 0:
            raise ProcessFailedError(result)
        return result

    async def _read(
        self,
        reader: asyncio.StreamReader,
        channel: ProcessChannel,
        capture: _Capture,
        callback: OutputCallback | None,
        callback_lock: asyncio.Lock,
    ) -> None:
        while chunk := await reader.read(self._settings.chunk_size_bytes):
            capture.append(channel, chunk)
            if callback is not None:
                # At most the two readers retain a chunk. No per-chunk tasks/queue.
                async with callback_lock:
                    try:
                        await callback(ProcessOutput(channel=channel, chunk=chunk))
                    except Exception as error:
                        raise OutputCallbackError() from error

    async def _write(self, writer: asyncio.StreamWriter, data: bytes) -> None:
        try:
            for offset in range(0, len(data), self._settings.chunk_size_bytes):
                writer.write(data[offset : offset + self._settings.chunk_size_bytes])
                await writer.drain()
        except (BrokenPipeError, ConnectionResetError):
            # A process may legitimately stop reading before consuming all input.
            return
        finally:
            writer.close()
        with suppress(BrokenPipeError, ConnectionResetError):
            await writer.wait_closed()

    async def _discard(self, reader: asyncio.StreamReader) -> None:
        while await reader.read(self._settings.chunk_size_bytes):
            continue

    async def _cleanup(
        self,
        process: asyncio.subprocess.Process,
        tasks: tuple[asyncio.Task[None], ...],
        grace: float | None,
    ) -> None:
        if process.stdin is not None:
            process.stdin.close()
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        # Cancelling a StreamReader task does NOT close its transport. Continue to
        # drain after stopping consumers, so a direct child can exit without a pipe
        # deadlock. A surviving descendant holding a pipe is outside this contract.
        drains = [
            asyncio.create_task(self._discard(reader))
            for reader in (process.stdout, process.stderr)
            if reader is not None
        ]
        try:
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    process.terminate()
            try:
                await asyncio.wait_for(
                    process.wait(), grace or self._settings.terminate_grace_seconds
                )
            except TimeoutError:
                if process.returncode is None:
                    with suppress(ProcessLookupError):
                        process.kill()
                await process.wait()
            if process.stdin is not None:
                with suppress(BrokenPipeError, ConnectionResetError):
                    await process.stdin.wait_closed()
            if drains:
                await asyncio.gather(*drains)
        finally:
            for task in drains:
                if not task.done():
                    task.cancel()
            if drains:
                await asyncio.gather(*drains, return_exceptions=True)
