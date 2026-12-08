"""Typed subprocess failures, with output retained separately from the message."""

from __future__ import annotations

from typing import ClassVar

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.catalog import SetupError
from setup_system.sdk.errors.models.error_definition import ErrorDefinition
from setup_system.sdk.models.process_result import ProcessResult

ERROR_PROCESS_EXECUTION_FAILED = ErrorDefinition(
    code="PROCESS_EXECUTION_FAILED",
    area=ErrorArea.PROCESS_EXECUTION,
    message="The child process did not complete successfully",
)
ERROR_PROCESS_LAUNCH_FAILED = ErrorDefinition(
    code="PROCESS_LAUNCH_FAILED",
    area=ErrorArea.PROCESS_EXECUTION,
    message="Unable to launch the requested process",
)
ERROR_PROCESS_TIMEOUT = ErrorDefinition(
    code="PROCESS_TIMEOUT",
    area=ErrorArea.PROCESS_EXECUTION,
    message="Process deadline expired",
)
ERROR_PROCESS_CAPTURE_EXCEEDED = ErrorDefinition(
    code="PROCESS_CAPTURE_EXCEEDED",
    area=ErrorArea.PROCESS_EXECUTION,
    message="The combined capture budget was exceeded. Process output is incomplete.",
)
ERROR_PROCESS_OUTPUT_CALLBACK_FAILED = ErrorDefinition(
    code="PROCESS_OUTPUT_CALLBACK_FAILED",
    area=ErrorArea.PROCESS_EXECUTION,
    message="The process output consumer failed",
)
ERROR_PROCESS_STATUS_UNAVAILABLE = ErrorDefinition(
    code="PROCESS_STATUS_UNAVAILABLE",
    area=ErrorArea.PROCESS_EXECUTION,
    message="The owned child has no final exit status",
)


class ProcessError(SetupError):
    descriptor: ClassVar[ErrorDefinition] = ERROR_PROCESS_EXECUTION_FAILED

    def __init__(self) -> None:
        super().__init__(self.descriptor)


class ProcessLaunchError(ProcessError):
    descriptor = ERROR_PROCESS_LAUNCH_FAILED


class ProcessTimeoutError(ProcessError):
    descriptor = ERROR_PROCESS_TIMEOUT


class CaptureLimitError(ProcessError):
    descriptor = ERROR_PROCESS_CAPTURE_EXCEEDED


class OutputCallbackError(ProcessError):
    descriptor = ERROR_PROCESS_OUTPUT_CALLBACK_FAILED


class ProcessFailedError(ProcessError):
    def __init__(self, result: ProcessResult) -> None:
        self.result = result
        super().__init__()
