"""Reinspect package versions using the retained executor observations."""

from typing import ClassVar

import anyio
from pydantic import TypeAdapter
from setup_system_debian_platform.packages import PackageResource
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.contracts.common import Inputs, Values
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Plan, Receipt, Result, StepPlan
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.runtime.context import PluginContext

from setup_plugin_debian.adapters import apt
from setup_plugin_debian.adapters.layout import (
    INSTALLED,
    require_installed_resource,
    verify_installation,
)
from setup_plugin_debian.models import RecoveryQuery


def inspect_record(io: WorkerThreadIO, request: RecoveryQuery) -> Result:
    native = request.receipt.result.resources
    expected = {(r.kind, r.identity) for r in request.step.resources}
    if (
        not expected
        or expected != {(r.kind, r.identity) for r in native}
        or not all(
            r.verified
            and r.kind == PackageResource.PACKAGE
            and r.remote_id is None
            and r.permissions is None
            and r.before_permissions is None
            for r in native
        )
    ):
        return Result(
            outcome=Outcome.UNKNOWN_OUTCOME,
            message="Use the original executor to inspect non-package or missing evidence.",
        )
    original = request.step.executor
    attestation = INSTALLED / "history" / original.plugin_id / original.release_digest
    if attestation.is_file():
        require_installed_resource(io, attestation, str(attestation.relative_to(INSTALLED)))
    else:
        # Independent readback uses the installed provider and the ledger's native observations.
        verify_installation(io, INSTALLED)
    for row in native:
        TypeAdapter(apt.PackageName).validate_python(row.identity)
    result = apt.verify_packages(
        io, Plan(summary="Inspect retained package versions", resources=list(native))
    )
    if result.outcome is not Outcome.COMPLETE:
        return Result(
            outcome=Outcome.UNKNOWN_OUTCOME,
            message="Inspect the installed versions and the package journal before confirming.",
        )
    return result


class RecoveryProvider:
    request_model: ClassVar[type[Inputs]] = RecoveryQuery

    async def inspect(self, request: CapabilityRequest, context: PluginContext) -> Values:
        return {
            "result": (
                await anyio.to_thread.run_sync(
                    inspect_record, context.io, RecoveryQuery.model_validate(request.payload)
                )
            ).model_dump(mode="json")
        }

    async def plan(self, request: CapabilityRequest, context: PluginContext) -> StepPlan:
        raise ValueError("Package recovery evidence is read-only")

    async def execute(self, step: StepPlan, context: PluginContext) -> Receipt:
        raise ValueError("Package recovery readback cannot execute a mutation")

    async def readback(
        self, step: StepPlan, receipt: Receipt | None, context: PluginContext
    ) -> Result:
        return await anyio.to_thread.run_sync(
            inspect_record, context.io, RecoveryQuery.model_validate(step.payload)
        )
