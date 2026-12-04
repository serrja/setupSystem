"""Deliver a single response to the installed executor's hidden terminal prompt."""

import hashlib
import os
import re
import stat
import sys
import tempfile
import time
from pathlib import Path
from threading import Event

import pexpect
from setup_system_sdk.adapters.process_logs import RECENT_OUTPUT_CHARS
from setup_system_sdk.adapters.redaction import StreamSanitizer
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import FailureReport, OperationError, ProcessDetails
from setup_system_sdk.contracts.native_execution import NativeFailureReply
from setup_system_sdk.contracts.transport import LIMIT

from setup_plugin_debian.adapters.layout import NATIVE_PYTHON


def read_child_failure(path: Path) -> FailureReport | None:
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
        ):
            raise ValueError("Unsafe native failure report")
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Oversized native failure report")
    return NativeFailureReply.model_validate_json(raw).report


def authorize(raw: bytes, response: bytes, stopped: Event) -> None:
    if not response or len(response) > 1024 or any(b < 32 or b == 127 for b in response):
        raise ValueError("Invalid terminal response")
    prompt_timeout = float(os.environ.get("SETUP_SYSTEM_NATIVE_PROMPT_TIMEOUT", "30"))
    if not 0.01 <= prompt_timeout <= 300:
        raise ValueError("Invalid authorization prompt timeout")
    with tempfile.TemporaryDirectory() as folder:
        request = Path(folder) / "request"
        failure_path = Path(folder) / "failure"
        with request.open("xb") as output:
            output.write(raw)
        if stopped.is_set():
            raise ValueError("Authorization cancelled before the executor started")
        child = pexpect.spawn(
            str(NATIVE_PYTHON),
            [
                "-I",
                "-B",
                "-m",
                "setup_plugin_debian.adapters.launcher",
                "--perform",
                str(request),
                hashlib.sha256(raw).hexdigest(),
            ],
            timeout=30,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(Path.home())},
        )
        sanitizer = StreamSanitizer((response.decode(errors="replace"),))
        recent = ""
        recent_truncated = False
        forward_error: OSError | None = None

        def forward(data: bytes, *, final: bool = False) -> None:
            nonlocal recent, recent_truncated, forward_error
            safe = sanitizer.feed(data, final=final)
            if not safe:
                return
            combined = recent + safe
            recent_truncated |= len(combined) > RECENT_OUTPUT_CHARS
            recent = combined[-RECENT_OUTPUT_CHARS:]
            if forward_error is None:
                try:
                    sys.stderr.write(safe)
                    sys.stderr.flush()
                except OSError as exc:
                    forward_error = exc

        deadline = time.monotonic() + prompt_timeout
        sent = False
        refused = False
        try:
            while True:
                hit = child.expect(
                    [
                        re.compile(rb"(?m)^(?:BECOME|SUDO|SU) password: \Z"),
                        pexpect.EOF,
                        re.compile(rb"(?s).{8192}"),
                        pexpect.TIMEOUT,
                    ],
                    timeout=2,
                )
                if hit != 3:
                    # TIMEOUT preserves the unmatched bytes in pexpect's internal buffer.
                    observed = child.before if isinstance(child.before, bytes) else b""
                    if isinstance(child.after, bytes):
                        observed += child.after
                    forward(observed)
                if hit == 1:
                    break
                if hit == 0:
                    # A passwordless transaction can already be running. Only an
                    # outstanding authentication prompt is a safe point to stop.
                    if stopped.is_set() or time.monotonic() >= deadline or sent or child.getecho():
                        refused = True
                        child.sendeof()
                    else:
                        child.sendline(response)
                        sent = True
        finally:
            try:
                forward(b"", final=True)
            finally:
                child.close()
        if forward_error is not None:
            combined = (
                recent + "\n[Terminal output forwarding failed; retained output may be incomplete.]"
            )
            recent_truncated |= len(combined) > RECENT_OUTPUT_CHARS
            recent = combined[-RECENT_OUTPUT_CHARS:]
        if refused:
            raise ValueError(
                "Native authorization was refused or cancelled; read back the operation"
            )
        if child.exitstatus != 0:
            import subprocess

            status = (
                child.exitstatus if child.exitstatus is not None else -(child.signalstatus or 1)
            )
            command = (
                str(NATIVE_PYTHON),
                "-I",
                "-B",
                "-m",
                "setup_plugin_debian.adapters.launcher",
                "--perform",
            )
            try:
                reported = read_child_failure(failure_path)
            except (OSError, ValueError) as exc:
                raise subprocess.CalledProcessError(status, command, stderr=recent) from exc
            if reported is not None:
                process = reported.process or ProcessDetails(
                    argv=command,
                    exit_code=status if status >= 0 else None,
                    signal=-status if status < 0 else None,
                )
                if recent and not process.stderr:
                    process = process.model_copy(
                        update={
                            "stderr": "Recent terminal output"
                            + (" (earlier output omitted)" if recent_truncated else "")
                            + ":\n"
                            + recent
                        }
                    )
                raise OperationError(reported.model_copy(update={"process": process}))
            raise subprocess.CalledProcessError(
                status,
                command,
                stderr=("Earlier PTY output omitted.\n" if recent_truncated else "") + recent,
            )
        if forward_error is not None:
            raise OperationError(
                FailureReport(
                    code=ErrorCode.STORAGE_UNAVAILABLE,
                    stage="native_diagnostics",
                    message="Native terminal output could not be forwarded",
                )
            ) from forward_error
