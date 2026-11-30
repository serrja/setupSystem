"""Plan package transactions against installed catalogs and verify exact versions."""

from pathlib import Path
from typing import ClassVar

import anyio
from setup_system_debian_platform.packages import PackageAction
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.contracts.common import Inputs, Values
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import CancellationPolicy, Outcome
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.operations import Plan, Receipt, Result, StepPlan, StepReview
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.runtime.context import PluginContext

from setup_plugin_debian.adapters import apt
from setup_plugin_debian.adapters.platform import current_target
from setup_plugin_debian.models import PackageRequest


def catalog(io: WorkerThreadIO, request: PackageRequest) -> Path:
    return apt.catalog_path(io, request.consumer, request.release_digest)


def proposal(io: WorkerThreadIO, request: PackageRequest, holdings: tuple[Resource, ...]) -> Plan:
    if not current_target(io)[1]:
        return Plan(
            summary="This release requires Debian 13 and a supported architecture.",
            outcome=Outcome.BLOCKED,
        )
    source = catalog(io, request)
    if request.action in apt.SERVICE_TRANSITIONS:
        return apt.service_plan(
            io, request.action, apt.Packages.model_validate_json(source.read_bytes())
        )
    if request.action in (LifecycleAction.INSTALL, LifecycleAction.UPDATE):
        return apt.package_plan(io, source.parent)
    if request.action is PackageAction.REMOVE_RETIRED:
        return apt.uninstall_plan(
            io, holdings, source.parent, apt.RetiredPackage.model_validate(request.inputs).name
        )
    return apt.uninstall_plan(io, holdings, source.parent)


def observe(io: WorkerThreadIO, request: PackageRequest, plan: Plan) -> Result:
    if request.action in apt.SERVICE_TRANSITIONS:
        policy = apt.Packages.model_validate_json(catalog(io, request).read_bytes())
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
                "installed": await anyio.to_thread.run_sync(
                    lambda: {name: apt.installed(context.io, name) for name in params.inventory}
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
        reviewed = await anyio.to_thread.run_sync(proposal, context.io, params, context.holdings)
        return {"proposal": reviewed.model_dump(mode="json")}

    async def plan(self, request: CapabilityRequest, context: PluginContext) -> StepPlan:
        params = PackageRequest.model_validate(request.payload)
        if params.evidence is not None or params.inventory:
            raise ValueError("Unexpected readback evidence during planning")
        reviewed = await anyio.to_thread.run_sync(proposal, context.io, params, context.holdings)
        if reviewed.outcome not in {Outcome.READY, Outcome.NO_CHANGES}:
            raise ValueError(reviewed.summary)
        return StepPlan(
            step_key=request.step_key,
            executor=context.executor,
            handler="packages",
            capability=request.capability,
            contract_version="2",
            payload=request.payload,
            review=StepReview.from_plan(reviewed),
            resources=tuple(reviewed.resources),
            permissions=frozenset({Permission.ROOT}),
            cancellation=CancellationPolicy.SAFE_BOUNDARY,
            lock_keys=("system.packages",),
        )

    async def execute(self, step: StepPlan, context: PluginContext) -> Receipt:
        return await context.execute_native()

    async def readback(
        self, step: StepPlan, receipt: Receipt | None, context: PluginContext
    ) -> Result:
        return await anyio.to_thread.run_sync(
            observe,
            context.io,
            PackageRequest.model_validate(step.payload),
            step.proposal(),
        )
