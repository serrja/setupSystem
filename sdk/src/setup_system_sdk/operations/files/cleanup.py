"""Run a fixed, normal-user Make recipe against its confirmed plugin plan."""

from __future__ import annotations

from pathlib import Path

from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import (
    FileResourceKind,
    ReceiptState,
    RecoveryStep,
    ResourceEffect,
    ResourceOwnership,
)
from setup_system_sdk.contracts.file_receipts import FileState
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.operations.files.file_publication import observe
from setup_system_sdk.operations.files.receipt_repository import (
    list_operations,
    load_operation,
    operation_folder,
)
from setup_system_sdk.operations.files.recovery import restore


def single_file_chain(path: Path, state: FileState) -> list[str]:
    """Match exact single-file receipts back to the operation that created the file."""
    relative = path.relative_to(Path.home()).as_posix()
    chain: list[str] = []
    previous = state
    records = []
    for name, status in list_operations():
        if status is ReceiptState.COMPLETE:
            operation = load_operation(operation_folder(name))
            if (
                len(operation.files) == 1
                and not operation.requested_directories
                and operation.files[0].verified
                and operation.files[0].relative == relative
            ):
                records.append((name, operation.files[0]))
    while len(chain) < 128:
        matches = [
            (name, row) for name, row in records if row.after == previous and name not in chain
        ]
        if len(matches) != 1:
            break
        name, row = matches[0]
        chain.append(name)
        if row.before is None:
            return chain
        previous = row.before
    raise ValueError("No unambiguous recovery chain leads to creation of this file")


def owned_file_removal(holdings: tuple[Resource, ...], path: Path) -> Plan:
    state = observe(path)
    if not state:
        return Plan(outcome=Outcome.NO_CHANGES, summary="The selected file is absent")
    own = next(
        (r for r in holdings if r.identity == str(path) and r.kind == FileResourceKind.FILE), None
    )
    if (
        not own
        or not own.cleanup
        or own.ownership != ResourceOwnership.CREATED
        or own.after != state.sha256
        or own.permissions != state.mode
    ):
        return Plan(outcome=Outcome.BLOCKED, summary="Review the unmanaged or modified file")
    chain = single_file_chain(path, state)
    return Plan(
        summary=f"Remove the verified owned file {path}",
        resources=[
            Resource(
                kind=FileResourceKind.FILE,
                identity=str(path),
                ownership=ResourceOwnership.CREATED,
                before=state.sha256,
                permissions=state.mode,
                cleanup=True,
                effect=ResourceEffect.REMOVE,
            )
        ],
        warnings=["Verified recovery receipts: " + ", ".join(chain)],
    )


def remove_owned_file(holdings: tuple[Resource, ...], path: Path, plan: Plan) -> Result:
    state = observe(path)
    if not state or owned_file_removal(holdings, path) != plan or plan.outcome != Outcome.READY:
        return Result(outcome=Outcome.BLOCKED, message="The selected file changed")
    chain = single_file_chain(path, state)
    for name in chain:
        if any(entry.status is RecoveryStep.CONFLICT for entry in restore(name)):
            return Result(outcome=Outcome.PARTIAL, message="File recovery requires review")
        restore(name, apply=True)
    ok = observe(path) is None
    return Result(
        outcome=Outcome.CHANGED if ok else Outcome.PARTIAL,
        message="Inspected the selected file after recovery",
        resources=plan.resources,
    )
