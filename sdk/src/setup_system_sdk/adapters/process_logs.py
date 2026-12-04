"""Persist sanitized command output independently of a worker generation."""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import BinaryIO, Literal
from uuid import UUID, uuid4

import anyio
from anyio.abc import ByteReceiveStream
from platformdirs import user_state_path

from setup_system_sdk.adapters.failure_reporting import failure_report
from setup_system_sdk.adapters.redaction import StreamSanitizer, arguments, clean
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import (
    OperationError,
    OutputLog,
    ProcessDetails,
)
from setup_system_sdk.ports.process import ProcessPort, ProcessSpec

# Enforce a per-stream disk quota and continue draining once it is exhausted.
STREAM_QUOTA = 8 * 1024 * 1024
RECENT_OUTPUT_CHARS = 2048
type Channel = Literal["stdout", "stderr"]

# Begin incomplete so a crash or full disk cannot leave a truncated file marked complete.
_OPEN, _COMPLETE, _QUOTA = b"P", b"C", b"Q"


def diagnostic_directory() -> Path:
    return user_state_path("setup-system") / "diagnostics"


@contextmanager
def diagnostic_store(folder: Path, *, create: bool) -> Iterator[int]:
    if not folder.is_absolute() or ".." in folder.parts or len(folder.parts) < 2:
        raise ValueError("A private absolute diagnostic directory is required")
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open("/", flags)
    try:
        for name in folder.parts[1:]:
            try:
                child = os.open(name, flags, dir_fd=descriptor)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(name, mode=0o700, dir_fd=descriptor)
                except FileExistsError:
                    pass
                child = os.open(name, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        info = os.fstat(descriptor)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError(f"Diagnostic store requires private ownership and mode: {folder}")
        yield descriptor
    finally:
        os.close(descriptor)


class ProcessLog:
    def __init__(
        self, folder: Path, secrets: tuple[str, ...] = (), *, identifier: UUID | None = None
    ) -> None:
        self.folder = folder
        self.identifier = identifier or uuid4()
        self.secrets = secrets
        self.missing: dict[Channel, str] = {}
        self.written: set[Channel] = set()
        self.recent: dict[Channel, str] = {}
        self.recent_truncated: set[Channel] = set()

    def recent_output(self, channel: Channel) -> str:
        """Return a bounded sanitized excerpt for the immediate failure report."""
        value = self.recent.get(channel, "")
        if not value:
            return ""
        omitted = " (earlier output omitted)" if channel in self.recent_truncated else ""
        return f"Recent {channel}{omitted}:\n{value}"

    def reference(self) -> OutputLog:
        return OutputLog(
            identifier=self.identifier,
            channels=tuple(sorted(self.written)),
            stdout_missing=self.missing.get("stdout"),
            stderr_missing=self.missing.get("stderr"),
        )

    async def drain(self, stream: ByteReceiveStream, channel: Channel) -> None:
        sanitizer = StreamSanitizer(self.secrets)
        writer: BinaryIO | None = None
        remaining = STREAM_QUOTA

        def open_stream() -> None:
            nonlocal writer
            try:
                with diagnostic_store(self.folder, create=True) as directory:
                    fd = os.open(
                        f"{self.identifier}.{channel}",
                        os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW,
                        0o600,
                        dir_fd=directory,
                    )
                    writer = os.fdopen(fd, "r+b", buffering=0)
                writer.write(_OPEN)
                self.written.add(channel)
            except OSError as exc:
                self.missing[channel] = f"Cannot store {channel}: {clean(str(exc), self.secrets)}"

        def save(text: str) -> None:
            nonlocal remaining
            if not text:
                return
            previous = self.recent.get(channel, "")
            combined = previous + text
            if len(combined) > RECENT_OUTPUT_CHARS:
                self.recent_truncated.add(channel)
            self.recent[channel] = combined[-RECENT_OUTPUT_CHARS:]
            if channel in self.missing or writer is None:
                return
            try:
                data = text.encode()
                if len(data) > remaining:
                    bounded = data[:remaining].decode(errors="ignore").encode()
                    os.pwrite(writer.fileno(), _QUOTA, 0)
                    data = bounded
                    self.missing[channel] = (
                        f"{channel} exceeded the {STREAM_QUOTA}-byte quota. Remainder unavailable."
                    )
                view = memoryview(data)
                while view:
                    view = view[writer.write(view) :]
                remaining -= len(data)
            except OSError as exc:
                self.missing[channel] = (
                    f"Remaining {channel} unavailable: {clean(str(exc), self.secrets)}"
                )

        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(open_stream)
            try:
                async for block in stream:
                    await anyio.to_thread.run_sync(save, sanitizer.feed(block))
            except (OSError, anyio.BrokenResourceError, anyio.ClosedResourceError) as exc:
                self.missing[channel] = f"Stream interrupted: {clean(str(exc), self.secrets)}"
            finally:
                await anyio.to_thread.run_sync(save, sanitizer.feed(b"", final=True))
                if writer is not None:
                    try:
                        if channel not in self.missing:
                            os.pwrite(writer.fileno(), _COMPLETE, 0)
                    except OSError as exc:
                        self.missing[channel] = (
                            f"Cannot seal {channel}: {clean(str(exc), self.secrets)}"
                        )
                    finally:
                        writer.close()


def read_output(folder: Path, log: OutputLog, channel: Channel) -> Iterator[str]:
    import codecs

    missing = log.stdout_missing if channel == "stdout" else log.stderr_missing
    try:
        with diagnostic_store(folder, create=False) as directory:
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
            fd = os.open(f"{log.identifier}.{channel}", flags, dir_fd=directory)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.getuid()
                    or info.st_mode & 0o077
                    or info.st_nlink != 1
                ):
                    raise PermissionError("Unsafe diagnostic stream")
                status = stream.read(1)
                if not missing and status != _COMPLETE:
                    missing = (
                        f"{channel} exceeded the {STREAM_QUOTA}-byte quota. Remainder unavailable."
                        if status == _QUOTA
                        else f"Recording of {channel} was interrupted. Remainder unavailable."
                    )
                decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
                remaining = STREAM_QUOTA
                while remaining and (block := stream.read(min(64 * 1024, remaining))):
                    remaining -= len(block)
                    yield decoder.decode(block)
                yield decoder.decode(b"", final=True)
    except FileNotFoundError:
        if channel in log.channels:
            missing = f"Stored {channel} is missing."
    except (OSError, ValueError) as error:
        missing = f"Cannot read {channel}: {clean(str(error))}"
    if missing:
        yield "\n[" + missing + "]"


async def run_logged(runner: ProcessPort, spec: ProcessSpec, *, folder: Path, stage: str) -> None:
    argv, secrets = arguments(spec.argv)
    log = ProcessLog(folder, secrets)
    status = None
    try:
        result = await runner.run(
            spec,
            stdout_sink=partial(log.drain, channel="stdout"),
            stderr_sink=partial(log.drain, channel="stderr"),
        )
        status = result.returncode
        if status == 0:
            return
        raise ChildProcessError(f"{Path(argv[0]).name} exited with status {status}")
    except Exception as exc:
        code = (
            ErrorCode.PROCESS_TIMEOUT if isinstance(exc, TimeoutError) else ErrorCode.PROCESS_FAILED
        )
        report = failure_report(exc, stage=stage, secrets=secrets, default_code=code)
        process = ProcessDetails(
            argv=argv,
            cwd=clean(str(spec.cwd), secrets) if spec.cwd else None,
            exit_code=status if status is not None and status >= 0 else None,
            signal=-status if status is not None and status < 0 else None,
            timeout=spec.timeout if isinstance(exc, TimeoutError) else None,
            stdout=log.recent_output("stdout"),
            stderr=log.recent_output("stderr"),
        )
        raise OperationError(
            report.model_copy(update={"process": process, "logs": (log.reference(),)})
        ) from exc
