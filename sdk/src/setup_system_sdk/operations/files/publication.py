"""Run a fixed, normal-user Make recipe against its confirmed plugin plan."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import anyio

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import (
    FileResourceKind,
    ResourceOwnership,
)
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.operations.files.file_publication import observe
from setup_system_sdk.operations.files.managed_files import apply_files
from setup_system_sdk.operations.files.receipt_repository import (
    load_operation,
)
from setup_system_sdk.operations.files.user_storage import checked_directory, inside_home
from setup_system_sdk.runtime.context import PluginContext


@dataclass(frozen=True)
class FilePublication:
    files: Callable[[str, PluginSettings, Inputs], dict[Path, bytes]]
    mode: Callable[[Path], int]
    preserve_unmanaged: bool
    holdings: tuple[Resource, ...]

    async def plan(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        return await anyio.to_thread.run_sync(self.prepare, action_id, settings, inputs)

    async def execute(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
        context: PluginContext,
    ) -> Result:
        return await anyio.to_thread.run_sync(self.mutate, action_id, settings, inputs, plan)

    def prepare(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> Plan:
        resources = []
        changed = False
        for path, content in self.files(action_id, settings, inputs).items():
            inside_home(path)
            checked_directory(path.parent)
            state = observe(path)
            before = state.sha256 if state else None
            after = hashlib.sha256(content).hexdigest()
            changed |= before != after
            resources.append(
                Resource(
                    kind=FileResourceKind.FILE,
                    identity=str(path),
                    before=before,
                    after=after,
                    ownership=ResourceOwnership.CREATED
                    if state is None
                    else (
                        ResourceOwnership.PREEXISTING
                        if before == after
                        else ResourceOwnership.MODIFIED
                    ),
                    cleanup=state is None,
                    before_permissions=state.mode if state else None,
                    permissions=state.mode if state else self.mode(path),
                )
            )
        proposal = Plan(
            summary=f"Review {len(resources)} file(s) for {action_id}",
            outcome=Outcome.READY if changed else Outcome.NO_CHANGES,
            resources=resources,
        )

        return self.review(proposal) if self.preserve_unmanaged else proposal

    def review(self, plan: Plan) -> Plan:
        owned = {(r.kind, r.identity): r for r in self.holdings}
        for row in plan.resources:
            previous = owned.get((row.kind, row.identity))
            if (
                previous
                and previous.after is not None
                and (row.before != previous.after or row.permissions != previous.permissions)
            ):
                return Plan(
                    summary=f"Review local changes to {row.identity}.",
                    outcome=Outcome.BLOCKED,
                )
            if (
                row.before is not None
                and row.before != row.after
                and (
                    previous is None
                    or previous.ownership is ResourceOwnership.PREEXISTING
                    or previous.after != row.before
                    or previous.permissions != row.permissions
                )
            ):
                return Plan(
                    summary=f"Preserve the unmanaged or locally edited file {row.identity}.",
                    outcome=Outcome.BLOCKED,
                )
            if (
                row.permissions is not None
                and self.mode(Path(row.identity)) & 0o100
                and not row.permissions & 0o100
            ):
                return Plan(
                    summary=f"Review the executable mode on {row.identity}.",
                    outcome=Outcome.BLOCKED,
                )
        return plan

    def mutate(
        self, action_id: str, settings: PluginSettings, inputs: Inputs, plan: Plan
    ) -> Result:
        desired = self.files(action_id, settings, inputs)
        if [(str(p), hashlib.sha256(b).hexdigest()) for p, b in desired.items()] != [
            (r.identity, r.after) for r in plan.resources
        ]:
            return Result(outcome=Outcome.BLOCKED, message="Desired file state changed")
        observed = {p: observe(p) for p in desired}
        if any(
            (state.sha256 if state else None) != row.before
            or (state.mode if state else self.mode(Path(row.identity))) != row.permissions
            for state, row in zip(observed.values(), plan.resources, strict=True)
        ):
            return Result(outcome=Outcome.BLOCKED, message="File state changed after confirmation")
        backup = apply_files(
            desired,
            expected=observed,
            modes={p: self.mode(p) for p, state in observed.items() if state is None},
        )
        return Result(
            outcome=Outcome.CHANGED,
            message="Files published",
            resources=plan.resources,
            recovery_id=backup.name,
            recovery_digest=load_operation(backup).publication_digest(),
        )

    async def verify(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        def matches(row: Resource) -> bool:
            if row.kind != FileResourceKind.FILE:
                return False
            state = observe(inside_home(Path(row.identity)))
            return bool(state and state.sha256 == row.after and state.mode == row.permissions)

        verified = bool(plan.resources) and await anyio.to_thread.run_sync(
            lambda: all(matches(r) for r in plan.resources)
        )
        return Result.observed(
            outcome=Outcome.COMPLETE if verified else Outcome.PARTIAL,
            message="File readback verified" if verified else "File readback differs",
            resources=plan.resources,
        )
