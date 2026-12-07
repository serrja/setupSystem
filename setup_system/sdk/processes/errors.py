"""Typed errors do not interpolate argv, stdin, environment or raw output."""

from __future__ import annotations

from .models import ProcessResult


class ProcessError(RuntimeError):
    """Base error at the subprocess boundary."""


class ProcessLaunchError(ProcessError):
    """The process could not be created on this platform/event loop."""


class ProcessTimeoutError(ProcessError):
    """The deadline expired; direct-child cleanup has completed before raising."""


class CaptureLimitError(ProcessError):
    """The output is incomplete and is deliberately not returned as a result."""


class OutputCallbackError(ProcessError):
    """A streaming consumer failed; the direct child has been cleaned up."""


class ProcessFailedError(ProcessError):
    def __init__(self, result: ProcessResult) -> None:
        self.result = result
        super().__init__(f"Process exited with status {result.returncode}")
