"""Plan package transactions against installed catalogs and verify exact versions."""

from __future__ import annotations

from typing import ClassVar, cast

import anyio

from setup_system.sdk.access import Permission
from setup_system.sdk.plugins import (
    CancellationPolicy,
    Inputs,
    LifecycleAction,
    Outcome,
    Plan,
    PluginContext,
    Result,
    StepPlan,
    StepReview,
    Values,
)
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system import CapabilityRequest, PackageSelection
from setup_system_plugin_debian.adapters import apt
from setup_system_plugin_debian.adapters.platform import current_target
from setup_system_plugin_debian.configuration.settings import Settings
from setup_system_plugin_debian.models import PackageRequest


def proposal(io: ThreadIO, settings: Settings, request: PackageRequest) -> Plan:
    if not current_target(io)[1]:
        return Plan(
            summary="This release requires Debian 13 and a supported architecture.",
            outcome=Outcome.BLOCKED,
        )
    policy = apt.package_policy(request.consumer)
    policy.validate_action(request.action)
    if request.action in apt.SERVICE_TRANSITIONS:
        return apt.service_plan(io, request.action, policy)
    if request.action in (LifecycleAction.INSTALL, LifecycleAction.UPDATE):
        return apt.package_plan(io, settings, request.consumer)
    return apt.uninstall_plan(io, request.consumer, PackageSelection.model_validate(request.inputs))


def observe(io: ThreadIO, request: PackageRequest, plan: Plan) -> Result:
    if request.action in apt.SERVICE_TRANSITIONS:
        policy = apt.package_policy(request.consumer)
        if not policy.service or len(plan.resources) != 1:
            raise ValueError("Missing reviewed system service")
        (row,) = plan.resources
        valid = (
            row.identity == "system/" + policy.service
            and apt.unit_info(io, policy.service).get("ActiveState") == row.after
        )
        return Result.observed(
            outcome=Outcome.COMPLETE if valid else Outcome.UNKNOWN_OUTCOME,
            message="Checked the reviewed system service",
            resources=plan.resources if valid else [],
        )
    if not plan.resources and plan.outcome is Outcome.NO_CHANGES:
        return Result(outcome=Outcome.NO_CHANGES, message=plan.summary)
    checked = apt.verify_packages(io, plan)
    if checked.outcome is Outcome.PARTIAL:
        verified = [
            row.model_copy(update={"verified": True})
            for row in plan.resources
            if apt.verify_packages(io, Plan(summary=plan.summary, resources=[row])).outcome
            is Outcome.COMPLETE
        ]
        return Result(
            outcome=Outcome.PARTIAL if verified else Outcome.UNKNOWN_OUTCOME,
            message="Checked each reviewed package version",
            resources=verified,
        )
    return checked


class PackageProvider:
    request_model: ClassVar[type[Inputs]] = PackageRequest

    async def inspect(self, request: CapabilityRequest, context: PluginContext) -> Values:
        params = PackageRequest.model_validate(request.payload)
        if params.inventory:
            return {
                "installed": cast(
                    Values,
                    await anyio.to_thread.run_sync(
                        lambda: apt.installed_versions(context.io, params.inventory)
                    ),
                )
            }
        if params.evidence is not None:
            result = await anyio.to_thread.run_sync(
                observe,
                context.io,
                params,
                Plan(summary="Verify packages", resources=list(params.evidence)),
            )
            return {"result": result.model_dump(mode="json")}
        reviewed = await anyio.to_thread.run_sync(
            proposal, context.io, Settings.model_validate(context.settings), params
        )
        return {"proposal": reviewed.model_dump(mode="json")}

    async def plan(self, request: CapabilityRequest, context: PluginContext) -> StepPlan:
        params = PackageRequest.model_validate(request.payload)
        if params.evidence is not None or params.inventory:
            raise ValueError("Unexpected readback evidence during planning")
        reviewed = await anyio.to_thread.run_sync(
            proposal, context.io, Settings.model_validate(context.settings), params
        )
        return StepPlan(
            step_key=request.step_key,
            plugin_id=context.plugin_id,
            handler="packages",
            capability=request.capability,
            payload=request.payload,
            review=StepReview.from_plan(reviewed),
            resources=tuple(reviewed.resources),
            permissions=frozenset({Permission.ROOT}),
            cancellation=CancellationPolicy.SAFE_BOUNDARY,
        )

    async def readback(self, step: StepPlan, context: PluginContext) -> Result:
        return await anyio.to_thread.run_sync(
            observe,
            context.io,
            PackageRequest.model_validate(step.payload),
            step.proposal(),
        )
