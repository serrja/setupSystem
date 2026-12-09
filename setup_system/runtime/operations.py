"""Own the current operation task, result and cancellation."""

from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

from setup_system.errors.catalog import ERROR_PLUGIN_LOAD_FAILED
from setup_system.runtime.errors import (
    ERROR_ACTION_IN_PROGRESS,
    ERROR_ACTION_NO_LONGER_CURRENT,
    ERROR_ACTION_NOT_READY,
)
from setup_system.runtime.execution import Execution
from setup_system.runtime.registry import Registry
from setup_system.sdk.access import (
    Interaction,
    Permission,
)
from setup_system.sdk.application import (
    Operation,
    OperationStatus,
    Preview,
)
from setup_system.sdk.errors import SetupError
from setup_system.sdk.plugins import (
    ActionMode,
    CancellationPolicy,
    Outcome,
    Result,
)


class Operations:
    def __init__(self, registry: Registry, execution: Execution) -> None:
        self.registry = registry
        self.execution = execution
        self._operation: Operation | None = None
        self._task: asyncio.Task[Result] | None = None

    def start(self, preview: Preview, interaction: Interaction) -> Operation:
        if self._task is not None and not self._task.done():
            raise SetupError(ERROR_ACTION_IN_PROGRESS)
        plugin = self.registry.plugin(preview.request.plugin_id)
        if plugin.definition is None:
            raise SetupError(ERROR_PLUGIN_LOAD_FAILED)
        action = plugin.definition.registry[preview.request.action_id].metadata
        if action.mode is ActionMode.READ_ONLY:
            raise SetupError(ERROR_ACTION_NOT_READY)
        if preview.plan.outcome is not Outcome.READY:
            raise SetupError(ERROR_ACTION_NOT_READY, preview.plan.summary)
        can_cancel = bool(
            Permission.ROOT not in action.permissions
            and all(
                step.cancellation != CancellationPolicy.SAFE_BOUNDARY for step in preview.plan.steps
            )
        )
        self._operation = Operation(
            id=uuid4(),
            plugin_id=preview.request.plugin_id,
            status=OperationStatus.RUNNING,
            can_cancel=can_cancel,
        )
        self._task = asyncio.create_task(
            self.execution.execute(self._operation.id, preview, interaction)
        )
        self._task.add_done_callback(self._finish)
        return self._operation

    def _finish(self, task: asyncio.Task[Result]) -> None:
        if not task.cancelled():
            task.exception()
        if self._task is task and self._operation is not None:
            self._operation = self._operation.model_copy(
                update={
                    "status": OperationStatus.COMPLETE,
                    "can_cancel": False,
                }
            )

    def active_operation(self) -> Operation | None:
        return self._operation

    async def result(self, operation_id: UUID) -> Result:
        task = self._task
        if task is None or self._operation is None or self._operation.id != operation_id:
            raise SetupError(ERROR_ACTION_NO_LONGER_CURRENT)
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.cancelled():
                return Result(
                    outcome=Outcome.CANCELLED, message="Cancelled. Check for partial changes."
                )
            raise

    def cancel(self, operation_id: UUID) -> bool:
        return bool(
            self._operation is not None
            and self._operation.id == operation_id
            and self._operation.can_cancel
            and self._task is not None
            and self._task.cancel()
        )

    async def close(self) -> None:
        if self._task is not None and self._operation is not None:
            self.cancel(self._operation.id)
            await asyncio.gather(self._task, return_exceptions=True)
