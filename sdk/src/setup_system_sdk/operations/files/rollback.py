"""Restore the exact home files named by a confirmed worker receipt."""

from functools import partial

import anyio

from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.enums.resources import ReceiptState, RecoveryStep
from setup_system_sdk.contracts.file_changes import FileChangeset, FileRollback
from setup_system_sdk.contracts.file_receipts import Operation
from setup_system_sdk.contracts.operations import Receipt, Result, StepPlan
from setup_system_sdk.operations.files import receipt_repository
from setup_system_sdk.operations.files.recovery import recover
from setup_system_sdk.operations.files.restore_files import LocalRecoveryFiles
from setup_system_sdk.operations.files.user_storage import target_path
from setup_system_sdk.runtime.context import PluginContext


def check_receipt(params: FileRollback, operation: Operation) -> None:
    if operation.run_id != params.backup or operation.requested_directories:
        raise ValueError("Unexpected recovery identity or directory publication")
    if operation.status not in {ReceiptState.COMPLETE, ReceiptState.RESTORED}:
        raise ValueError("Incomplete file receipt")
    if operation.publication_digest() != params.publication_digest:
        raise ValueError("File journal differs from the confirmed executor receipt")
    approved = {row.identity: row for row in params.resources}
    entries = {str(target_path(row.relative)): row for row in operation.files}
    if approved.keys() != entries.keys() or len(approved) != len(params.resources):
        raise ValueError("File receipt does not cover the exact approved changeset")
    for identity, row in entries.items():
        item = approved[identity]
        if (
            not row.verified
            or row.after.sha256 != item.after
            or row.after.mode != item.permissions
            or (row.before.sha256 if row.before else None) != item.before
            or (row.before.mode if row.before else None) != item.before_permissions
        ):
            raise ValueError("File receipt differs from the approved fingerprints or permissions")


def plan(original: StepPlan, receipt: Receipt) -> StepPlan:
    if original.capability:
        raise ValueError("A delegated step needs its provider's recovery handler")
    params = FileRollback.from_receipt(original, receipt)
    changes = FileChangeset(params.resources)
    folder = receipt_repository.operation_folder(params.backup)
    operation = receipt_repository.load_operation(folder)
    check_receipt(params, operation)
    entries = recover(
        folder,
        apply=False,
        journal=receipt_repository,
        files=LocalRecoveryFiles(),
        check=partial(check_receipt, params),
    )
    if any(e.status is RecoveryStep.CONFLICT for e in entries):
        raise ValueError("A managed file changed since the operation")
    return StepPlan(
        step_key=original.step_key,
        executor=original.executor,
        handler=FileRollback.handler_id,
        contract_version=FileRollback.contract_version,
        payload=params.model_dump(mode="json"),
        resources=changes.reversed(),
        permissions=frozenset({Permission.USER_FILES}),
        lock_keys=original.lock_keys,
    )


def restore_step(step: StepPlan, *, apply: bool) -> Result:
    params = FileRollback.model_validate(step.payload)
    if (
        step.step_key != params.step_key
        or step.executor != params.executor
        or FileChangeset.approved(params.resources).reversed() != step.resources
    ):
        raise ValueError("Rollback resources or executor differ from the original file publication")
    folder = receipt_repository.operation_folder(params.backup)
    entries = recover(
        folder,
        apply=apply,
        journal=receipt_repository,
        files=LocalRecoveryFiles(),
        check=partial(check_receipt, params),
    )
    if apply:
        return Result(
            outcome=Outcome.CHANGED,
            message="Processed file rollback",
            resources=list(step.resources),
        )
    verified = entries and all(row.status is RecoveryStep.ALREADY_RESTORED for row in entries)
    return Result.observed(
        outcome=Outcome.COMPLETE if verified else Outcome.UNKNOWN_OUTCOME,
        message="Checked original file fingerprints",
        resources=list(step.resources) if verified else [],
    )


class FileRollbackHandler:
    """The built-in reversible file publication contract."""

    contract = FileRollback

    async def plan(self, original: StepPlan, receipt: Receipt) -> StepPlan:
        return await anyio.to_thread.run_sync(plan, original, receipt)

    async def execute(self, step: StepPlan, context: PluginContext) -> Receipt:
        result = await anyio.to_thread.run_sync(partial(restore_step, step, apply=True))
        return Receipt(
            operation_id=context.operation_id,
            step_key=step.step_key,
            executor=context.executor,
            result=result,
        )

    async def readback(
        self, step: StepPlan, receipt: Receipt | None, context: PluginContext
    ) -> Result:
        return await anyio.to_thread.run_sync(partial(restore_step, step, apply=False))
