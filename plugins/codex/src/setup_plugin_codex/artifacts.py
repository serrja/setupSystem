"""Manage official Codex binaries, scoped configuration, and reviewed instructions."""

from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import FileResourceKind, ResourceEffect
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.operations.files.cleanup import owned_file_removal, remove_owned_file
from setup_system_sdk.operations.files.file_publication import observe
from setup_system_sdk.runtime.bindings import ActionCall, bounded

from setup_plugin_codex.models import Settings

from . import release


@bounded
def install_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    return release.plan(call.holdings, call.action_id, release.resolve(call.io))


@bounded
def install(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    return release.install(call.io, call.holdings, call.action_id, plan)


@bounded
def removal_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    return owned_file_removal(call.holdings, release.binary())


@bounded
def remove(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    return remove_owned_file(call.holdings, release.binary(), plan)


async def verify(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    (row,) = plan.resources
    if row.kind != FileResourceKind.FILE or row.identity != str(release.binary()):
        raise ValueError("The approved resource does not identify the reviewed CLI binary")
    current = await run_sync(observe, release.binary())
    ok = (
        current is None
        if row.effect == ResourceEffect.REMOVE
        else bool(current and current.sha256 == row.after and current.mode == row.permissions)
    )
    return Result.observed(
        outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
        message="Official CLI verified" if ok else "Installed CLI differs",
        resources=plan.resources,
    )
