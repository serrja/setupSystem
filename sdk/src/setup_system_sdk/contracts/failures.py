"""Structured, serializable failures shared by adapters, workers and the host."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import Field

from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.errors import DownloadFailure, ErrorCode
from setup_system_sdk.contracts.enums.operation import Outcome


class Cause(Inputs):
    exception: str
    message: str
    frames: tuple[str, ...] = ()
    causes: tuple[Cause, ...] = ()


class ProcessDetails(Inputs):
    argv: tuple[str, ...]
    cwd: str | None = None
    exit_code: int | None = None
    signal: int | None = None
    timeout: float | None = None
    stdout: str = ""
    stderr: str = ""


class HTTPDetails(Inputs):
    kind: DownloadFailure
    host: str | None = None
    status: int | None = None


class OutputLog(Inputs):
    """An opaque reference to files in the host's private diagnostic store."""

    identifier: UUID
    channels: tuple[Literal["stdout", "stderr"], ...] = ()
    stdout_missing: str | None = None
    stderr_missing: str | None = None


class FailureReport(Inputs):
    code: ErrorCode
    message: str = Field(min_length=1)
    stage: str | None = None
    hint: str | None = None
    field: tuple[str | int, ...] = ()
    operation_id: UUID | None = None
    diagnostic_id: UUID | None = None
    plugin_id: str | None = None
    action_id: str | None = None
    generation: str | None = None
    release_digest: str | None = None
    cancelled: bool | None = None
    retryable: bool = False
    cause: Cause | None = None
    process: ProcessDetails | None = None
    http: HTTPDetails | None = None
    logs: tuple[OutputLog, ...] = ()
    related: tuple[FailureReport, ...] = ()
    outcome: Outcome | None = None
    recovery: str | None = None


class OperationError(RuntimeError):
    def __init__(self, detail: FailureReport) -> None:
        super().__init__(detail.message)
        self.detail = detail
