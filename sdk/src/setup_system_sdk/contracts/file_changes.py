"""The approved subset of observed home files changed by a publication."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID

from setup_system_sdk.contracts.common import Identifier, Inputs
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.enums.resources import FileResourceKind, ResourceEffect
from setup_system_sdk.contracts.file_receipts import RunId
from setup_system_sdk.contracts.operations import Executor, Receipt, StepPlan
from setup_system_sdk.contracts.resources import Resource


@dataclass(frozen=True)
class FileChangeset:
    files: tuple[Resource, ...]

    @classmethod
    def approved(cls, observations: Iterable[Resource]) -> "FileChangeset":
        changes = []
        seen = set()
        for row in observations:
            if (
                row.kind != FileResourceKind.FILE
                or row.effect is not ResourceEffect.ENSURE
                or row.identity in seen
                or not row.after
                or row.permissions is None
                or (row.before is None) != (row.before_permissions is None)
            ):
                raise ValueError(
                    "Expected distinct file publications with approved fingerprints and permissions"
                )
            seen.add(row.identity)
            if row.before != row.after or row.before_permissions != row.permissions:
                changes.append(row)
        return cls(tuple(changes))

    def reversed(self) -> tuple[Resource, ...]:
        return tuple(
            r.model_copy(
                update={
                    "before": r.after,
                    "after": r.before,
                    "before_permissions": r.permissions,
                    "permissions": r.before_permissions,
                    "effect": ResourceEffect.ENSURE
                    if r.before is not None
                    else ResourceEffect.REMOVE,
                }
            )
            for r in self.files
        )


class FileRollback(Inputs):
    handler_id: ClassVar[str] = "restore-files"
    contract_version: ClassVar[str] = "2"
    source_operation_id: UUID
    step_key: Identifier
    executor: Executor
    backup: RunId
    publication_digest: Digest
    resources: tuple[Resource, ...]

    @classmethod
    def from_receipt(cls, step: StepPlan, receipt: Receipt) -> "FileRollback":
        receipt.validate_for(receipt.operation_id, step)
        changes = FileChangeset.approved(step.resources)
        if (
            not receipt.result.recovery_id
            or not receipt.result.recovery_digest
            or not changes.files
        ):
            raise ValueError("This step has no local file publication evidence")
        executed = {r.identity for r in receipt.result.resources}
        if not all(row.identity in executed for row in changes.files):
            raise ValueError("Execution did not identify every approved file change")
        return cls(
            source_operation_id=receipt.operation_id,
            step_key=step.step_key,
            executor=step.executor,
            backup=receipt.result.recovery_id,
            publication_digest=receipt.result.recovery_digest,
            resources=changes.files,
        )
