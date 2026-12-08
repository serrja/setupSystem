"""Subprocess contracts for extension handlers."""

from __future__ import annotations

from setup_system.sdk.enums.process_channel import ProcessChannel
from setup_system.sdk.errors.process import (
    CaptureLimitError,
    OutputCallbackError,
    ProcessError,
    ProcessFailedError,
    ProcessLaunchError,
    ProcessTimeoutError,
)
from setup_system.sdk.models.process_output import ProcessOutput
from setup_system.sdk.models.process_request import ProcessRequest
from setup_system.sdk.models.process_result import ProcessResult

from .process_runner import OutputCallback, ProcessRunner
from .thread import NativeProcess, ThreadIO

__all__ = (
    "CaptureLimitError",
    "NativeProcess",
    "OutputCallback",
    "OutputCallbackError",
    "ProcessChannel",
    "ProcessError",
    "ProcessFailedError",
    "ProcessLaunchError",
    "ProcessOutput",
    "ProcessRequest",
    "ProcessResult",
    "ProcessRunner",
    "ProcessTimeoutError",
    "ThreadIO",
)
