"""Explicit graphical login activation using Debian greetd, cage and GTK Greeter."""

from __future__ import annotations

import hashlib
from pathlib import Path

import anyio
from setup_system_debian_platform.native import (
    NativeOperation,
    current_boot_identity,
    current_target,
    run_native_operation,
)
from setup_system_debian_platform.system_facts import SystemSnapshot
from setup_system_plugin_linux.files.directories import user_directories
from setup_system_plugin_linux.posix.account_identity import TargetUser
from setup_system_plugin_linux.posix.identity import resolve_target, user_environment

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import (
    FileResourceKind,
    Inputs,
    LifecycleAction,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceOwnership,
    Result,
    Values,
)
from setup_system.sdk.plugins.context import require_context
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system import CapabilityRequest
from setup_system_plugin_greeter.enums import PluginAction, ResourceKind
from setup_system_plugin_greeter.models import Confirmation

from .login import DesktopSystem
from .models import DesktopPlan


async def platform_facts(context: PluginContext | None, detail: str = "target") -> Values:
    if context is None:
        raise ValueError("The action requires a selected platform provider")
    return await context.inspect_provider(
        CapabilityRequest(
            capability="system.platform", step_key="platform", payload={"detail": detail}
        )
    )


def facts(
    io: ThreadIO,
    user: TargetUser,
    roots: dict[str, Path],
    session: SystemSnapshot | None = None,
) -> DesktopPlan:
    if session is None and not current_target(io)[1]:
        raise ValueError("Graphical login activation requires Debian 13.")
    return DesktopSystem(io).plan(user, user_environment(user, roots), snapshot=session)


def snapshot(
    io: ThreadIO, session: SystemSnapshot | None = None, boot: str | None = None
) -> tuple[DesktopPlan, Confirmation]:
    user = resolve_target(None)
    roots = user_directories()
    native = facts(io, user, roots, session)
    return native, Confirmation(
        user=user.name,
        roots=roots,
        boot=boot if boot is not None else current_boot_identity(io),
        consent=native.consent,
    )


def activate_plan(
    io: ThreadIO, session: SystemSnapshot | None = None, boot: str | None = None
) -> Plan:
    native, confirmation = snapshot(io, session, boot)
    rows = [
        Resource(
            kind=FileResourceKind.FILE,
            identity=str(f.path),
            before=f.observed,
            after=hashlib.sha256(f.content).hexdigest(),
            permissions=f.mode,
            ownership=ResourceOwnership.MODIFIED
            if f.observed or str(f.path) in native.consent.deferred
            else ResourceOwnership.CREATED,
        )
        for f in native.files
    ]
    ready = (
        native.previous_target == "graphical.target"
        and native.consent.manager_enabled
        and all(
            r.before == r.after and item.observed_mode == r.permissions
            for r, item in zip(rows, native.files, strict=True)
        )
    )
    return Plan(
        summary=f"Enable greetd for {native.target.name} and make graphical.target the default.",
        warnings=[
            "The change affects graphical logins on this machine. Reboot remains separate.",
            *("Revalidate: " + p for p in native.consent.deferred),
        ],
        outcome=Outcome.NO_CHANGES if ready else Outcome.READY,
        resources=[
            *rows,
            Resource(
                kind=ResourceKind.SERVICE,
                identity="greetd.service",
                before=str(native.consent.manager_enabled),
                after="enabled",
                ownership=ResourceOwnership.MODIFIED,
            ),
            Resource(
                kind=ResourceKind.TARGET,
                identity="default.target",
                before=native.previous_target,
                after="graphical.target",
                ownership=ResourceOwnership.MODIFIED,
            ),
            Resource(
                kind=ResourceKind.BOOT,
                identity=confirmation.boot,
                before=native.consent.intended,
                ownership=ResourceOwnership.PREEXISTING,
            ),
        ],
    )


def uninstall_guard() -> Plan | None:
    from .login_boot import manager_enabled
    from .login_files import DesktopPaths, LoginFiles

    if manager_enabled(LoginFiles(DesktopPaths(), 0)):
        return Plan(
            outcome=Outcome.BLOCKED,
            summary="Select and verify another login manager before uninstalling greetd.",
        )
    return None


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    async def login_plan(self, context: PluginContext | None) -> Plan:
        facts = await platform_facts(context, "session")
        boot = facts.get("boot")
        if facts.get("supported") is not True or not isinstance(boot, str):
            return Plan(
                summary="Graphical login requires a supported Debian target.",
                outcome=Outcome.BLOCKED,
            )
        return await anyio.to_thread.run_sync(
            activate_plan,
            require_context(self.context).io,
            SystemSnapshot.model_validate(facts["session"]),
            boot,
        )

    async def plan(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        if action_id == PluginAction.ACTIVATE_LOGIN:
            return await self.login_plan(context)
        if action_id == LifecycleAction.UNINSTALL:
            blocked = await anyio.to_thread.run_sync(uninstall_guard)
            if blocked:
                return blocked
        return await require_context(context).plan_declared(action_id, inputs)

    async def observe_login(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        observed = await self.login_plan(context)
        return Result.observed(
            outcome=Outcome.CHANGED
            if observed.outcome == Outcome.NO_CHANGES
            and {(r.kind, r.identity, r.after, r.permissions) for r in observed.resources}
            == {(r.kind, r.identity, r.after, r.permissions) for r in plan.resources}
            else Outcome.PARTIAL,
            message="Effective login service, configuration and default target checked.",
            resources=plan.resources,
        )


def apply_native(
    io: ThreadIO, action_id: str, settings: PluginSettings, inputs: Inputs, plan: Plan
) -> None:
    if action_id != PluginAction.ACTIVATE_LOGIN or activate_plan(io) != plan:
        raise ValueError("Login consent changed.")
    _, confirmation = snapshot(io)
    if (
        confirmation.boot != plan.resource(ResourceKind.BOOT).identity
        or confirmation.consent.intended != plan.resource(ResourceKind.BOOT).before
    ):
        raise ValueError("Recheck the selected login identity.")
    run_native_operation(io, NativeOperation.GREETER, confirmation.model_dump(mode="json"))


def activate(io: ThreadIO, change: Confirmation) -> None:
    if not current_target(io)[1] or current_boot_identity(io) != change.boot:
        raise ValueError("Boot identity changed.")
    account = resolve_target(change.user)
    system = DesktopSystem(io)
    native = system.revalidate(change.consent, account, user_environment(account, change.roots))
    system.apply(native)
