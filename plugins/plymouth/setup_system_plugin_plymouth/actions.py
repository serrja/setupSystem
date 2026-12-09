"""Prepare a recoverable graphical initramfs prompt for an existing LUKS root."""

from __future__ import annotations

import hashlib
import stat
from functools import partial
from pathlib import Path

import anyio
from pydantic import TypeAdapter
from setup_system_debian_platform.native import (
    NativeOperation,
    current_target,
    run_native_operation,
)
from setup_system_debian_platform.packages import PackageResource
from setup_system_plugin_linux.posix.system_paths import protected

from setup_system.sdk.access import NativeAction, Permission
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import (
    CancellationPolicy,
    FileResourceKind,
    Inputs,
    LifecycleAction,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceOwnership,
    Result,
    StepPlan,
    StepReview,
    Values,
)
from setup_system.sdk.plugins.context import require_context
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system import CapabilityRequest
from setup_system_plugin_plymouth.enums import ResourceKind
from setup_system_plugin_plymouth.models import Confirmation

from . import boot
from .boot_files import backup_files, digest


async def platform_facts(context: PluginContext | None, detail: str = "target") -> Values:
    if context is None:
        raise ValueError("The action requires a selected platform provider")
    return await context.inspect_provider(
        CapabilityRequest(
            capability="system.platform", step_key="platform", payload={"detail": detail}
        )
    )


def prepare(
    io: ThreadIO, action: str, packages: Plan | None = None, supported: bool | None = None
) -> Plan:
    if action not in {
        LifecycleAction.INSTALL,
        LifecycleAction.UPDATE,
        LifecycleAction.CONFIGURE,
        LifecycleAction.CHECK,
    }:
        raise ValueError("Unsupported Plymouth action.")
    if not (current_target(io)[1] if supported is None else supported):
        return Plan(summary="Plymouth requires Debian 13.", outcome=Outcome.BLOCKED)
    facts = boot.inspect_unlock(io)
    if facts.blockers or not facts.identity:
        return Plan(
            summary=" ".join(facts.blockers) or "Cannot verify boot topology.",
            outcome=Outcome.BLOCKED,
        )
    if "console-setup" in facts.packages:
        return Plan(
            summary="Install console keyboard tools on the Regional settings page first.",
            outcome=Outcome.BLOCKED,
        )
    ready = boot.is_current(io)
    if action == LifecycleAction.CHECK:
        return Plan(
            summary="Boot files inspected. Confirm password and fallback after a test boot.",
            outcome=Outcome.NO_CHANGES if ready else Outcome.NEEDS_USER_ACTION,
        )
    if facts.packages and action == LifecycleAction.CONFIGURE:
        return Plan(
            summary="Select Install to include backup before Debian's package triggers.",
            outcome=Outcome.BLOCKED,
        )
    if packages and packages.outcome not in (Outcome.NO_CHANGES, Outcome.READY):
        return packages
    files = boot._desired()
    current = boot.BOOT / ("initrd.img-" + boot._kernel())
    images = (
        sorted(boot.BOOT.glob("initrd.img-*"))
        if packages and packages.outcome == Outcome.READY
        else [current]
    )
    resources = [
        Resource(
            kind=ResourceKind.BOOT, identity=facts.identity, ownership=ResourceOwnership.PREEXISTING
        ),
        *(
            Resource(
                kind=FileResourceKind.FILE,
                identity=str(path),
                before=digest(path),
                after=hashlib.sha256(content).hexdigest(),
                ownership=ResourceOwnership.MODIFIED
                if path.exists()
                else ResourceOwnership.CREATED,
            )
            for path, content in files.items()
        ),
        *(
            Resource(
                kind=ResourceKind.BOOT_FILE,
                identity=str(path),
                before=facts.identity,
                ownership=ResourceOwnership.MODIFIED,
            )
            for path in (*images, boot.BOOT / "grub/grub.cfg", boot._verification_path())
        ),
    ]
    return Plan(
        summary="Back up selected boot files, rebuild initramfs and verify the GRUB fallback.",
        warnings=[
            "The protected action rechecks crypttab for existing interactive password entries.",
            "Package rollback is limited. Test graphical and text unlock on the authorized target.",
        ],
        resources=resources,
        outcome=Outcome.NO_CHANGES
        if ready and (not packages or packages.outcome == Outcome.NO_CHANGES)
        else Outcome.READY,
    )


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    package_capability = "system.packages"

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        facts = await platform_facts(context, "observations")
        plan = await anyio.to_thread.run_sync(
            partial(
                prepare,
                require_context(self.context).io,
                LifecycleAction.CHECK,
                supported=facts.get("supported") is True,
            )
        )
        observations = TypeAdapter(list[str]).validate_python(facts.get("observations", []))
        return Result(outcome=plan.outcome, message="\n".join((plan.summary, *observations)))

    async def plan(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        if context is None:
            raise ValueError("Plymouth requires a selected platform provider")
        supported = (await platform_facts(context)).get("supported") is True
        if not supported or action_id == LifecycleAction.CHECK:
            return await anyio.to_thread.run_sync(
                partial(prepare, require_context(self.context).io, action_id, supported=supported)
            )
        request = CapabilityRequest(
            capability=self.package_capability,
            step_key="packages",
            payload={
                "action": action_id,
                "consumer": "plymouth",
                "inputs": {},
            },
        )
        packages = None
        if action_id in {LifecycleAction.INSTALL, LifecycleAction.UPDATE}:
            packages = Plan.model_validate((await context.inspect_provider(request))["proposal"])
        config = await anyio.to_thread.run_sync(
            prepare, require_context(self.context).io, action_id, packages, supported
        )
        if config.outcome not in {Outcome.READY, Outcome.NO_CHANGES}:
            return config
        steps = []

        def local(key: str, proposal: Plan) -> StepPlan:
            return StepPlan(
                step_key=key,
                plugin_id=context.plugin_id,
                handler=action_id,
                permissions=frozenset({Permission.ROOT}),
                cancellation=CancellationPolicy.SAFE_BOUNDARY,
                review=StepReview.from_plan(proposal),
                resources=tuple(proposal.resources),
            )

        if packages and packages.outcome == Outcome.READY:
            resource = Resource(
                kind=ResourceKind.BOOT_BACKUP,
                identity=config.resource(ResourceKind.BOOT).identity,
                after=config.resource(ResourceKind.BOOT).identity,
                ownership=ResourceOwnership.CREATED,
            )
            backup = Plan(
                summary="Preserve boot files before package triggers", resources=[resource]
            )
            steps.append(local("backup", backup))
            package_step = await context.plan_provider(request)
            if tuple(packages.resources) != package_step.resources:
                raise ValueError("Package closure changed")
            steps.append(package_step)
        steps.append(local("config", config))
        return Plan(
            summary=config.summary,
            warnings=config.warnings,
            outcome=config.outcome,
            resources=[r for step in steps for r in step.resources],
            steps=tuple(steps),
        )

    async def verify(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        if not context or not plan.steps:
            return await anyio.to_thread.run_sync(
                observe_boot, require_context(self.context).io, plan
            )
        observed = []
        for step in plan.steps:
            if step.capability:
                facts = await context.inspect_provider(
                    CapabilityRequest(
                        capability=step.capability,
                        step_key=step.step_key,
                        payload={
                            **step.payload,
                            "evidence": [r.model_dump(mode="json") for r in step.resources],
                        },
                    )
                )
                result = Result.model_validate(facts["result"])
            elif step.step_key == "backup":
                continue
            else:
                result = await anyio.to_thread.run_sync(
                    observe_boot, require_context(self.context).io, step.proposal()
                )
            if result.outcome not in {
                Outcome.COMPLETE,
                Outcome.CHANGED,
                Outcome.NEEDS_REBOOT,
                Outcome.NO_CHANGES,
            }:
                return result
            observed.extend(result.resources)
        return Result(
            outcome=Outcome.NEEDS_REBOOT,
            message="Verify both unlock paths on an authorized test boot.",
            resources=observed,
        )


def observe_boot(io: ThreadIO, plan: Plan) -> Result:
    facts = boot.inspect_unlock(io)
    if facts.blockers or not facts.identity or not boot.is_current(io):
        return Result(outcome=Outcome.PARTIAL, message="Boot file readback is incomplete.")
    rows = []
    for row in plan.resources:
        path = Path(row.identity)
        actual: str | None
        if row.kind == PackageResource.PACKAGE:
            continue
        if row.kind == ResourceKind.BOOT:
            actual = facts.identity
        elif row.kind == FileResourceKind.FILE:
            actual = digest(path)
            if actual is None or actual != row.after:
                break
        elif row.kind == ResourceKind.BOOT_FILE:
            protected(path, directory=False)
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size == 0 or info.st_uid != 0:
                break
            # Restricted initramfs bytes remain private; snapshotted inode facts are readable.
            actual = f"stat:{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}"
        else:
            break
        rows.append(row.model_copy(update={"after": actual, "verified": True}))
    if len(rows) != len(plan.resources):
        return Result(
            outcome=Outcome.PARTIAL,
            message="Some boot resources require inspection.",
            resources=rows,
        )
    return Result(
        outcome=Outcome.NEEDS_REBOOT,
        message="Verify graphical and text unlock on an authorized test boot.",
        resources=rows,
    )


def apply_native_step(io: ThreadIO, request: NativeAction, step: StepPlan) -> None:
    confirmation = Confirmation.model_validate(
        {
            "action": request.action_id,
            "plan": step.proposal().model_dump(mode="json"),
            "step_key": step.step_key,
            "operation": request.operation_id,
        }
    )
    run_native_operation(io, NativeOperation.PLYMOUTH, confirmation.model_dump(mode="json"))


def apply_boot(io: ThreadIO, change: Confirmation) -> None:
    import os

    if os.geteuid() != 0 or not current_target(io)[1]:
        raise ValueError("Unsupported native execution context")
    observed = boot.inspect_unlock(io)
    if observed.blockers or not observed.identity:
        raise ValueError("Boot facts changed")
    if change.step_key == "backup":
        (row,) = change.plan.resources
        if (row.kind, row.identity, row.after) != (
            "boot-backup",
            observed.identity,
            observed.identity,
        ):
            raise ValueError("Boot backup identity changed")
        destination = boot.STATE / ("before-packages-" + str(change.operation))
        protected(destination)
        destination.mkdir(mode=0o700, parents=True, exist_ok=False)
        paths = (
            *sorted(boot.BOOT.glob("initrd.img-*")),
            boot.BOOT / "grub/grub.cfg",
            *boot._desired(),
            boot._verification_path(),
        )
        for path in paths:
            protected(path, directory=False)
        backup_files(destination, paths)
        if boot.inspect_unlock(io).identity != observed.identity:
            raise ValueError("Boot state changed during backup")
        return
    current = prepare(io, change.action)
    if (
        current != change.plan
        or observed.packages
        or observed.identity != change.plan.resource(ResourceKind.BOOT).identity
    ):
        raise ValueError("Boot prerequisites or reviewed files changed")
    if current.outcome == Outcome.READY:
        boot.apply_unlock(io, observed.identity)
