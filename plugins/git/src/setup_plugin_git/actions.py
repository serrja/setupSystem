"""Manage Git author identities and owned SSH keys."""

from __future__ import annotations

from collections.abc import Callable
from importlib.resources import files as package_files
from pathlib import Path

from setup_plugin_git import keys, local_keys
from setup_plugin_git.identities import (
    Edit,
    Identity,
    ImportIdentity,
    Style,
    UseIdentity,
    checkout_edits,
    configure,
    import_identity,
    publish,
    style_changes,
    verified_identity,
)
from setup_plugin_git.models import CleanupKeys, Settings
from setup_system.sdk.plugins import (
    ActionCall,
    ActionServices,
    Inputs,
    Outcome,
    Plan,
    Result,
    bounded,
)
from setup_system.sdk.processes import ThreadIO


class PluginActions(ActionServices):
    package_folder = Path(str(package_files("setup_plugin_git").joinpath("resources")))
    executable = "/usr/bin/git"


class IdentityFiles[I: Inputs]:
    def __init__(
        self,
        edits: Callable[[ThreadIO, I], list[Edit]],
        verify_identity: Callable[[ThreadIO, I], bool] | None = None,
    ) -> None:
        self.edits = edits
        self.verify_identity = verify_identity

    @bounded
    def plan(self, call: ActionCall[Settings, I]) -> Plan:
        resources = [edit.resource() for edit in self.edits(call.io, call.inputs)]
        changed = any(r.before != r.after for r in resources)
        return Plan(
            summary=f"Review {call.action_id} for the displayed Git configuration files",
            outcome=Outcome.READY if changed else Outcome.NO_CHANGES,
            resources=resources,
        )

    @bounded
    def execute(self, call: ActionCall[Settings, I], plan: Plan) -> Result:
        edits = self.edits(call.io, call.inputs)
        if [edit.resource() for edit in edits] != list(plan.resources):
            return Result(outcome=Outcome.BLOCKED, message="Git files changed after confirmation")
        publish(edits)
        return Result(
            outcome=Outcome.CHANGED,
            message="Identity published",
            resources=plan.resources,
        )

    @bounded
    def verify(self, call: ActionCall[Settings, I], plan: Plan) -> Result:
        current = [edit.resource() for edit in self.edits(call.io, call.inputs)]
        verified = [(r.identity, r.before, r.permissions) for r in current] == [
            (r.identity, r.after, r.permissions) for r in plan.resources
        ]
        if verified and self.verify_identity:
            verified = self.verify_identity(call.io, call.inputs)
        return Result.observed(
            outcome=Outcome.COMPLETE if verified else Outcome.PARTIAL,
            message="Git identity verified" if verified else "Git identity readback differs",
            resources=plan.resources,
        )


identity_files = IdentityFiles[Identity](configure)
imported_files = IdentityFiles[ImportIdentity](import_identity)
checkout_files = IdentityFiles[UseIdentity](checkout_edits, verified_identity)
style_files = IdentityFiles[Style](lambda io, _inputs: style_changes(io))


def host_guard(settings: Settings, host: str) -> Plan | None:
    if host not in {"github.com", settings.enterprise_host}:
        return Plan(outcome=Outcome.BLOCKED, summary="Approve this enterprise host in Settings")
    return None


@bounded
def generate_plan(call: ActionCall[Settings, local_keys.Generate]) -> Plan:
    return local_keys.generate_plan(call.io, call.inputs)


@bounded
def generate(call: ActionCall[Settings, local_keys.Generate], plan: Plan) -> Result:
    return local_keys.generate(call.io, call.inputs, plan)


@bounded
def verify_generate(call: ActionCall[Settings, local_keys.Generate], plan: Plan) -> Result:
    return local_keys.verify_generation(call.io, call.inputs, plan)


@bounded
def remove_files_plan(call: ActionCall[Settings, local_keys.RemoveLocal]) -> Plan:
    return local_keys.removal_plan(call.io, call.inputs)


@bounded
def remove_files(call: ActionCall[Settings, local_keys.RemoveLocal], plan: Plan) -> Result:
    return local_keys.remove(call.io, call.inputs, plan)


@bounded
def verify_remove_files(call: ActionCall[Settings, local_keys.RemoveLocal], plan: Plan) -> Result:
    return Result.observed(
        outcome=Outcome.COMPLETE if local_keys.removed(plan) else Outcome.PARTIAL,
        message="Checked the reviewed local key files",
        resources=plan.resources,
    )


@bounded
def upload_plan(call: ActionCall[Settings, keys.Upload]) -> Plan:
    return host_guard(call.settings, call.inputs.host) or keys.plan_upload(call.io, call.inputs)


@bounded
def upload(call: ActionCall[Settings, keys.Upload], plan: Plan) -> Result:
    return keys.upload(call.io, call.inputs, plan)


@bounded
def verify_upload(call: ActionCall[Settings, keys.Upload], plan: Plan) -> Result:
    return keys.verify_upload(call.io, call.inputs, plan)


@bounded
def revoke_plan(call: ActionCall[Settings, keys.Revoke]) -> Plan:
    return host_guard(call.settings, call.inputs.host) or keys.plan_revoke(call.io, call.inputs)


@bounded
def revoke(call: ActionCall[Settings, keys.Revoke], plan: Plan) -> Result:
    return keys.revoke(call.io, call.inputs, plan)


@bounded
def verify_revoke(call: ActionCall[Settings, keys.Revoke], plan: Plan) -> Result:
    return keys.verify_revoke(call.io, call.inputs, plan)


@bounded
def probe_plan(call: ActionCall[Settings, keys.Probe]) -> Plan:
    return host_guard(call.settings, call.inputs.host) or keys.access(call.io, call.inputs)


@bounded
def cleanup_plan(call: ActionCall[Settings, CleanupKeys]) -> Plan:
    return keys.cleanup_plan(
        call.io, call.inputs.keys, {"github.com", call.settings.enterprise_host}
    )


@bounded
def cleanup(call: ActionCall[Settings, CleanupKeys], plan: Plan) -> Result:
    return keys.cleanup(call.io, call.inputs.keys, plan)


@bounded
def verify_cleanup(call: ActionCall[Settings, CleanupKeys], plan: Plan) -> Result:
    return keys.cleanup(call.io, call.inputs.keys, plan, readback=True)
