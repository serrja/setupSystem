"""System package cleanup with a protected catalog and exact removal closure."""

from __future__ import annotations

import os
from typing import ClassVar

import anyio
from pydantic import JsonValue
from setup_system_debian_platform.native import NativeOperation
from setup_system_debian_platform.packages import PackageResource

from setup_system.sdk.access import Permission
from setup_system.sdk.paths import user_paths
from setup_system.sdk.plugins import (
    CancellationPolicy,
    Inputs,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceEffect,
    ResourceOwnership,
    Result,
    StepPlan,
    StepReview,
    Values,
)
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system import CapabilityRequest
from setup_system_plugin_debian.adapters import cleanup as native
from setup_system_plugin_debian.adapters.native import run_native_operation
from setup_system_plugin_debian.adapters.platform import current_target
from setup_system_plugin_debian.configuration.cleanup_catalog import CLEANUP_CATALOG
from setup_system_plugin_debian.models.cleanup_input import CleanupInput as CleanupInput
from setup_system_plugin_debian.models.cleanup_request import CleanupRequest as CleanupRequest


def cleanup_request(payload: Values) -> CleanupRequest:
    return CleanupRequest.model_validate(payload)


def cleanup_plan(io: ThreadIO, params: CleanupRequest) -> tuple[Plan, native.Confirmation | None]:
    mode = native.Mode(params.action)
    selected = CleanupInput.model_validate(params.inputs).packages
    user = user_paths()
    rows = native.preview(io, mode, selected, os.getuid(), user.config_dir)
    if rows is None:
        return Plan(
            outcome=Outcome.NO_CHANGES, summary="No selected packages require removal"
        ), None
    catalog = CLEANUP_CATALOG
    fingerprint = native.digest(rows)
    plan = Plan(
        outcome=Outcome.READY if rows else Outcome.NO_CHANGES,
        summary=f"Review {len(rows)} package removals",
        warnings=[catalog[row.name].reason for row in rows],
        resources=[
            Resource(
                kind=PackageResource.PACKAGE,
                identity=row.name,
                ownership=ResourceOwnership.PREEXISTING,
                before=f"{row.architecture}:{row.version}:{fingerprint}",
                effect=ResourceEffect.REMOVE,
            )
            for row in rows
        ],
    )
    return plan, native.Confirmation(
        mode=mode,
        selected=selected,
        caller_uid=os.getuid(),
        config_home=str(user.config_dir),
        expected=fingerprint,
    )


def run_cleanup(io: ThreadIO, params: CleanupRequest, expected: Plan) -> None:
    plan, confirmation = cleanup_plan(io, params)
    if plan != expected:
        raise ValueError("Package inventory changed")
    if plan.outcome == Outcome.READY and confirmation is not None:
        run_native_operation(io, NativeOperation.CLEANUP, confirmation.model_dump(mode="json"))


def readback(io: ThreadIO, params: CleanupRequest, rows: tuple[Resource, ...]) -> Result:
    arch, supported = current_target(io)
    if not supported:
        return Result(outcome=Outcome.UNKNOWN_OUTCOME, message="Cannot inspect this platform")
    current = native.inventory(io, [row.identity for row in rows], native.Mode(params.action), arch)
    present = set() if current is None else {row.name for row in current}
    observed = [r.model_copy(update={"verified": True}) for r in rows if r.identity not in present]
    return Result(
        outcome=Outcome.COMPLETE
        if not present
        else Outcome.PARTIAL
        if observed
        else Outcome.UNKNOWN_OUTCOME,
        message="Checked the selected package states",
        resources=observed,
    )


class CleanupProvider:
    request_model: ClassVar[type[Inputs]] = CleanupRequest

    async def inspect(self, request: CapabilityRequest, context: PluginContext) -> Values:
        params = cleanup_request(request.payload)
        if params.action == "choices":
            return {"choices": list[JsonValue](sorted(CLEANUP_CATALOG))}
        if params.action == "inspect":
            arch, supported = await anyio.to_thread.run_sync(current_target, context.io)
            if supported:
                keys = list(CLEANUP_CATALOG)
                present = await anyio.to_thread.run_sync(
                    native.inventory, context.io, keys, native.Mode.REMOVE, arch
                )
                return {
                    "result": Result(
                        outcome=Outcome.READY if present is not None else Outcome.NO_CHANGES,
                        message=", ".join(r.name for r in present)
                        if present is not None
                        else "No installed candidates",
                    ).model_dump(mode="json")
                }
            return {
                "result": Result(
                    outcome=Outcome.BLOCKED, message="Unsupported platform"
                ).model_dump(mode="json")
            }
        if params.evidence is not None:
            return {
                "result": (
                    await anyio.to_thread.run_sync(readback, context.io, params, params.evidence)
                ).model_dump(mode="json")
            }
        plan, _ = await anyio.to_thread.run_sync(cleanup_plan, context.io, params)
        return {"proposal": plan.model_dump(mode="json")}

    async def plan(self, request: CapabilityRequest, context: PluginContext) -> StepPlan:
        params = cleanup_request(request.payload)
        plan, _ = await anyio.to_thread.run_sync(cleanup_plan, context.io, params)
        return StepPlan(
            step_key=request.step_key,
            plugin_id=context.plugin_id,
            capability=request.capability,
            handler="package-cleanup",
            review=StepReview.from_plan(plan),
            payload=request.payload,
            resources=tuple(plan.resources),
            permissions=frozenset({Permission.ROOT, Permission.REMOVE_PREEXISTING}),
            cancellation=CancellationPolicy.SAFE_BOUNDARY,
        )

    async def readback(self, step: StepPlan, context: PluginContext) -> Result:
        return await anyio.to_thread.run_sync(
            readback, context.io, cleanup_request(step.payload), step.resources
        )
