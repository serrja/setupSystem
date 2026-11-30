"""Append safe diagnostic events independently of the recovery ledger."""

import fcntl
import os
import stat
from pathlib import Path
from uuid import UUID

import anyio
from setup_system_sdk.adapters.failure_reporting import failure_report
from setup_system_sdk.adapters.process_logs import diagnostic_store
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.failures import FailureReport, OperationError
from setup_system_sdk.contracts.operations import ActionEvent, Executor


class JournalEvent(Inputs):
    operation_id: UUID
    executor: Executor
    event: ActionEvent


class Journal:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    async def emit(self, operation: UUID, executor: Executor, event: ActionEvent) -> None:
        line = (
            JournalEvent(operation_id=operation, executor=executor, event=event)
            .model_dump_json()
            .encode()
            + b"\n"
        )

        await anyio.to_thread.run_sync(self._append, "events.jsonl", line)

    def _append(self, name: str, line: bytes) -> None:
        with diagnostic_store(self.folder, create=True) as folder:
            descriptor = os.open(
                name,
                os.O_APPEND
                | os.O_WRONLY
                | os.O_CREAT
                | os.O_CLOEXEC
                | os.O_NOFOLLOW
                | os.O_NONBLOCK,
                0o600,
                dir_fd=folder,
            )
            try:
                info = os.fstat(descriptor)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.getuid()
                    or info.st_nlink != 1
                    or info.st_mode & 0o077
                ):
                    raise ValueError("Unsafe diagnostic journal")
                fcntl.flock(descriptor, fcntl.LOCK_EX)
                view = memoryview(line)
                while view:
                    view = view[os.write(descriptor, view) :]
                if name == "failures.jsonl":
                    os.fsync(descriptor)
            finally:
                os.close(descriptor)

    def record_failure(
        self,
        detail: FailureReport,
        failure: BaseException,
        *,
        stage: str,
        plugin_id: str | None = None,
        executor: Executor | None = None,
        exit_code: int | None = None,
    ) -> None:
        """Persist the same sanitized failure presented to the operator."""
        report = failure_report(
            failure if detail.cause is None else OperationError(detail),
            stage=stage,
            operation_id=detail.operation_id,
            component=plugin_id,
            generation=executor.generation if executor else None,
            release_digest=executor.release_digest if executor else None,
        )
        detail = detail.model_copy(
            update={
                "stage": detail.stage or stage,
                "cause": detail.cause or report.cause,
                "plugin_id": detail.plugin_id or plugin_id,
                "generation": detail.generation or report.generation,
                "release_digest": detail.release_digest or report.release_digest,
            }
        )
        self._append("failures.jsonl", detail.model_dump_json(exclude_none=True).encode() + b"\n")

    async def emit_failure(
        self,
        detail: FailureReport,
        failure: BaseException,
        *,
        stage: str,
        plugin_id: str | None = None,
        executor: Executor | None = None,
        exit_code: int | None = None,
    ) -> None:
        await anyio.to_thread.run_sync(
            lambda: self.record_failure(
                detail,
                failure,
                stage=stage,
                plugin_id=plugin_id,
                executor=executor,
                exit_code=exit_code,
            )
        )
