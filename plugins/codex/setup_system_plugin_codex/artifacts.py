"""Manage official Codex binaries, scoped configuration, and reviewed instructions."""

from __future__ import annotations

import anyio
from setup_system_plugin_linux.files.cleanup import file_removal, remove_file
from setup_system_plugin_linux.files.file_publication import observe

from setup_system.sdk.plugins import (
    ActionCall,
    FileResourceKind,
    Inputs,
    Outcome,
    Plan,
    ResourceEffect,
    Result,
    bounded,
)
from setup_system_plugin_codex.configuration.settings import Settings

from . import release


@bounded
def install_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    return release.plan(call.settings, call.action_id, release.resolve(call.io, call.settings))


@bounded
def install(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    return release.install(call.io, call.settings, call.action_id, plan)


@bounded
def removal_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    return file_removal(release.binary(call.settings))


@bounded
def remove(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    return remove_file(release.binary(call.settings), plan)


async def verify(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    (row,) = plan.resources
    if row.kind != FileResourceKind.FILE or row.identity != str(release.binary(call.settings)):
        raise ValueError("The approved resource does not identify the reviewed CLI binary")
    current = await anyio.to_thread.run_sync(observe, release.binary(call.settings))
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
