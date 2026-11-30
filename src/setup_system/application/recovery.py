"""Inspect retained evidence before offering a separately confirmed recovery action."""

from contextlib import ExitStack
from datetime import datetime
from enum import StrEnum
from uuid import UUID

import anyio
from pydantic import ValidationError
from setup_system_sdk.contracts.common import ActionId, Identifier, Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Executor, Result

from setup_system.application.authorization import Authorize
from setup_system.application.ledger import ResumePlan
from setup_system.application.operations import OperationService, failed_result
from setup_system.application.ports.plugins import PluginRegistry
from setup_system.application.ports.storage import OperationView as Operation
from setup_system.application.ports.storage import Repositories, UnitOfWork
from setup_system.domain.confirmation import Approval
from setup_system.domain.confirmation import ConfirmedSnapshot as Snapshot
from setup_system.domain.operations import (
    SUCCESS,
    OperationPhase,
    RollbackPhase,
    StepEvidence,
    StepPhase,
)


class OperationHistoryItem(Inputs):
    operation_id: str
    plugin_id: Identifier
    action_id: ActionId
    phase: OperationPhase
    outcome: Outcome | None
    started: datetime | None

    @classmethod
    def from_record(cls, row: Operation) -> "OperationHistoryItem":
        return cls(
            operation_id=row.id,
            plugin_id=row.plugin,
            action_id=row.action,
            phase=row.phase,
            outcome=row.outcome,
            started=datetime.fromisoformat(row.started) if row.started else None,
        )


class RecoveryAction(StrEnum):
    ROLLBACK = "rollback"
    RESUME = "resume"


async def _rollback_candidate(repos: Repositories, op: Operation, snapshot: Snapshot) -> bool:
    if (
        op.outcome not in SUCCESS
        or snapshot.rollback_of
        or not snapshot.plan.steps
        or await repos.operations.rollback_phase(op.id) is not None
    ):
        return False
    steps = await repos.operations.steps(op.id)
    if len(steps) != len(snapshot.plan.steps):
        return False
    for state, step in zip(steps, snapshot.plan.steps, strict=True):
        if (
            state.phase is not StepPhase.VERIFIED
            or step.capability
            or step.executor != snapshot.executor
            or state.step_key != step.step_key
        ):
            return False
        applied = StepEvidence.decode(state.receipt).applied
        if applied is None or not applied.result.recovery_id:
            return False
    return True


async def retained_for_recovery(uow: UnitOfWork, plugin: str, registry: PluginRegistry) -> bool:
    candidates: dict[Executor, set[str]] = {}
    async with uow.read() as repos:
        for row in await repos.operations.history():
            if row.historical:
                continue
            unfinished = row.phase is not OperationPhase.VERIFIED
            if unfinished and row.plugin == plugin:
                return True
            confirmation = await repos.operations.confirmation(row.id)
            try:
                snapshot = (
                    Approval(
                        payload=confirmation.snapshot.encode(),
                        sha256=confirmation.approval_sha256 or "",
                    ).open()
                    if confirmation
                    else None
                )
            except ValidationError:
                snapshot = None
            if snapshot:
                if plugin not in {e.plugin_id for e in snapshot.executors()}:
                    continue
                if unfinished:
                    return True
            marker = await repos.operations.rollback_phase(row.id)
            if marker is RollbackPhase.VERIFIED:
                continue
            if row.plugin == plugin and marker in (
                RollbackPhase.PREPARED,
                RollbackPhase.UNRESOLVED,
            ):
                return True
            if row.outcome not in SUCCESS:
                continue
            if snapshot is None and row.plugin == plugin and confirmation and confirmation.recovery:
                # Historical journals can hold a file receipt without revision-three steps.
                return True
            for state in await repos.operations.steps(row.id):
                if state.phase is not StepPhase.VERIFIED:
                    continue
                try:
                    receipt = StepEvidence.decode(state.receipt).applied
                except ValidationError:
                    if row.plugin == plugin or snapshot:
                        return True
                    continue
                if (
                    not receipt
                    or not receipt.result.recovery_id
                    or plugin not in (row.plugin, receipt.executor.plugin_id)
                ):
                    continue
                if (
                    not snapshot
                    or str(receipt.operation_id) != row.id
                    or receipt.step_key != state.step_key
                ):
                    return True
                candidates.setdefault(snapshot.executor, set()).add(snapshot.action_id)
    for identity, actions in candidates.items():
        try:
            release = await anyio.to_thread.run_sync(registry.resolve_executor, identity)
        except (OSError, ValueError):
            # Preserve the remaining files while the owner repairs the execution environment.
            return True
        if any(
            action.id in actions and action.supports_rollback for action in release.manifest.actions
        ):
            return True
    return False


class RecoveryService:
    def __init__(self, uow: UnitOfWork, operations: OperationService) -> None:
        self.uow = uow
        self.operations = operations

    async def history(
        self, plugin: str | None = None, *, unfinished: bool = False
    ) -> list[OperationHistoryItem]:
        async with self.uow.read() as repos:
            return [
                OperationHistoryItem.from_record(r)
                for r in await repos.operations.history(plugin, unfinished=unfinished)
            ]

    async def available(self, action: RecoveryAction) -> list[OperationHistoryItem]:
        candidates = []
        async with self.uow.read() as repos:
            for row in await repos.operations.history(
                unfinished=action is not RecoveryAction.ROLLBACK
            ):
                if row.historical or row.id in {str(key) for key in self.operations.pending}:
                    continue
                doc = await repos.operations.confirmation(row.id)
                try:
                    snapshot = (
                        Approval(
                            payload=doc.snapshot.encode(), sha256=doc.approval_sha256 or ""
                        ).open()
                        if doc
                        else None
                    )
                except ValidationError:
                    snapshot = None
                if snapshot is None:
                    continue
                if action is RecoveryAction.RESUME or (
                    action is RecoveryAction.ROLLBACK
                    and row.phase is OperationPhase.VERIFIED
                    and await _rollback_candidate(repos, row, snapshot)
                ):
                    candidates.append(OperationHistoryItem.from_record(row))
        if action is RecoveryAction.ROLLBACK:
            available = []
            for item in candidates:
                try:
                    await self.rollback(UUID(item.operation_id))
                except (ValueError, RuntimeError, OSError):
                    continue
                available.append(item)
            return available
        return candidates

    async def inspect(self, operation: UUID) -> Result:
        key = str(operation)
        async with self.uow.read() as repos:
            document = await repos.operations.confirmation(key)
            if document is None:
                raise ValueError("The original confirmation is missing")
            snapshot = Approval(
                payload=document.snapshot.encode(), sha256=document.approval_sha256 or ""
            ).open()
        async with self.operations.locks(
            ["operation/" + key, "plugin/" + snapshot.executor.plugin_id],
            wait=False,
        ):
            with ExitStack() as leases:
                try:
                    leases.enter_context(self.operations.registry.leases(snapshot.executors()))
                except ValueError as exc:
                    return await self.operations.record_failure(
                        failed_result(exc, snapshot, "acquire_recovery_lease")
                    )
                async with self.uow.read() as repos:
                    rows = await repos.operations.steps(key)
                if [r.step_key for r in rows] != [s.step_key for s in snapshot.plan.steps]:
                    return Result(
                        outcome=Outcome.UNKNOWN_OUTCOME,
                        message="Recover the original execution steps before resuming.",
                    )
                for state, step in zip(rows, snapshot.plan.steps, strict=True):
                    if state.phase in (StepPhase.PREPARED, StepPhase.VERIFIED):
                        continue
                    receipt = StepEvidence.decode(state.receipt).applied
                    async with self.operations.locks(
                        ["step/" + k for k in step.lock_keys], wait=True
                    ):
                        observed = await self.operations.readback(snapshot, step, receipt)
                        try:
                            await self.operations.ledger.record_verified(operation, step, observed)
                        except ValueError as exc:
                            observed = failed_result(exc, snapshot, "record_recovery_readback")
                            await self.operations.ledger.record_verified(operation, step, observed)
                        if observed.outcome is Outcome.NOT_APPLIED:
                            continue
                        if observed.outcome not in SUCCESS:
                            return await self.operations.record_failure(observed)
        return Result(
            outcome=Outcome.NEEDS_USER_ACTION,
            message="Readback recorded. Review the recovery plan before changing any resources.",
        )

    async def rollback(self, operation: UUID) -> Snapshot:
        return await self.operations.rollback_plan(operation)

    async def plan(self, operation: UUID) -> ResumePlan:
        proposal = await self.operations.ledger.resume_plan(operation)
        with self.operations.registry.leases(proposal.snapshot.executors()):
            return proposal

    async def apply(
        self, plan: ResumePlan, approval: Approval, authorize: Authorize | None = None
    ) -> Result:
        return await self.operations.apply(approval, authorize, resume=plan)
