"""Portable process execution contract."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from setup_system.sdk.models.process_output import ProcessOutput
from setup_system.sdk.models.process_request import ProcessRequest
from setup_system.sdk.models.process_result import ProcessResult

OutputCallback = Callable[[ProcessOutput], Awaitable[None]]


class ProcessRunner(Protocol):
    async def run(
        self, request: ProcessRequest, *, on_output: OutputCallback | None = None
    ) -> ProcessResult: ...
