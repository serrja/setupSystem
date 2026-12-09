"""Plan catalog selections, guard each native change and read back signed revisions."""

from __future__ import annotations

import os
import re
import subprocess

import anyio
import httpx
import yaml
from setup_system_debian_platform.native import TOOL, current_target
from setup_system_debian_platform.tool import query
from setup_system_plugin_linux.posix.system_paths import protected

from setup_system.sdk.plugins import (
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceEffect,
    ResourceOwnership,
    Result,
    Values,
)
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system import CapabilityRequest
from setup_system_plugin_snap import daemon
from setup_system_plugin_snap.catalog import catalog
from setup_system_plugin_snap.configuration.settings import Settings
from setup_system_plugin_snap.enums import SnapAction, SnapResource
from setup_system_plugin_snap.models.approval import Approval as Approval
from setup_system_plugin_snap.models.approved_change import ApprovedChange as ApprovedChange
from setup_system_plugin_snap.models.selection import Selection
from setup_system_plugin_snap.store import Revision, StoreSpec, latest
from setup_system_plugin_snap.types.catalog_types import CatalogIdentity

SYSTEM_SNAP = "snapd"
SYSTEM_IDENTITY: CatalogIdentity = (
    "PMrrV4ml8uWuEUDBT8dSGnKUYbevVhc4",
    "canonical",
    "verified",
    "strict",
)
FAILURES = (
    OSError,
    ValueError,
    TimeoutError,
    httpx.HTTPError,
    subprocess.SubprocessError,
    yaml.YAMLError,
)


async def platform_facts(context: PluginContext | None, detail: str = "target") -> Values:
    if context is None:
        raise ValueError("The action requires a selected platform provider")
    return await context.inspect_provider(
        CapabilityRequest(
            capability="system.platform", step_key="platform", payload={"detail": detail}
        )
    )


def expected_identity(settings: Settings, name: str) -> CatalogIdentity | None:
    entry = catalog(settings.catalog_entries).get(name)
    if entry:
        return (
            entry.snap_id,
            entry.publisher_id,
            entry.publisher_validation,
            entry.confinement,
        )
    return SYSTEM_IDENTITY if name == SYSTEM_SNAP else None


async def observation(io: ThreadIO, settings: Settings, item: daemon.Native) -> Revision:
    identity = expected_identity(settings, item.name)
    if identity and item.id != identity[0]:
        raise ValueError("The installed application has a different Store identity")
    return await daemon.actual(
        io,
        settings,
        item,
        identity[1] if identity else None,
        identity[2] if identity else "verified",
        identity[3] if identity else "strict",
    )


async def inventory(local: httpx.AsyncClient) -> tuple[dict[str, daemon.Native], set[str]] | None:
    """Return active revisions and all installed names, or None for a clean inventory."""
    rows = await daemon.installed(local, all_revisions=True)
    if rows is None:
        return None
    active_rows = [item for item in rows if item.status == "active"]
    active = {item.name: item for item in active_rows}
    if len(active) != len(active_rows):
        raise ValueError("The active snapd inventory is ambiguous")
    return active, {item.name for item in rows}


async def plan_selection(
    io: ThreadIO,
    settings: Settings,
    action: SnapAction,
    selection: Selection,
    local: httpx.AsyncClient,
    store: httpx.AsyncClient,
    context: PluginContext | None = None,
) -> Plan:
    if context is not None:
        facts = await platform_facts(context)
        raw_arch = facts.get("arch")
        supported = facts.get("supported") is True
        if not isinstance(raw_arch, str):
            raise ValueError("Expected platform architecture")
        arch = raw_arch
    elif os.geteuid() == 0:
        arch, supported = await anyio.to_thread.run_sync(current_target, io)
    else:
        raise ValueError("The Snap action requires a selected platform provider")
    entries = catalog(settings.catalog_entries)
    selected = selection.applications
    if not set(selected) <= entries.keys():
        raise ValueError("Select applications from the approved Snap catalog")
    if not supported or any(arch not in entries[name].platforms for name in selected):
        return Plan(
            outcome=Outcome.BLOCKED,
            summary="This catalog selection requires a supported Debian platform.",
        )
    installed = await inventory(local)
    current, present_names = ({}, set()) if installed is None else installed
    resources: list[Resource] = []
    visited: set[str] = set()
    path: set[str] = set()
    specs: dict[str, StoreSpec] = {}
    warnings: list[str] = []

    async def visit(name: str) -> None:
        if name in visited:
            return
        if name in path or len(path) + len(visited) >= 48:
            raise ValueError("The snap dependency graph is ambiguous or too large")
        path.add(name)
        identity = expected_identity(settings, name)
        if name in present_names and name not in current:
            raise ValueError("Inspect the installed inactive revisions before proceeding")
        observed = await observation(io, settings, current[name]) if name in current else None
        old = observed.model_dump_json() if observed else None
        desired = old
        effect = ResourceEffect.ENSURE
        owner = ResourceOwnership.PREEXISTING
        if action is SnapAction.REMOVE_APPS:
            if observed:
                effect = ResourceEffect.REMOVE
                desired = None
                warnings.append(entries[name].removal)
        elif action is SnapAction.CHECK_APPS:
            pass
        elif observed and (name not in selected or action is SnapAction.INSTALL_APPS):
            pass
        else:
            if not observed and name in selected:
                if action is SnapAction.UPDATE_APPS:
                    raise ValueError("Install the selected application before updating it")
                if context is not None:
                    package_names = entries[name].debian_packages
                    facts = await context.inspect_provider(
                        CapabilityRequest(
                            capability="system.packages",
                            step_key="inventory",
                            payload={
                                "action": "install",
                                "consumer": "snap",
                                "inventory": list(package_names),
                            },
                        )
                    )
                    versions = facts.get("installed")
                    if not isinstance(versions, dict) or set(versions) != set(package_names):
                        raise ValueError("Incomplete package inventory")
                    version = next((value for value in versions.values() if value), None)
                elif os.geteuid() == 0:
                    version = None
                    for package_name in entries[name].debian_packages:
                        version = await anyio.to_thread.run_sync(
                            query, io, TOOL, "installed", package_name
                        )
                        if version:
                            break
                else:
                    raise ValueError("A verified package inventory is required")
                if version:
                    raise ValueError(
                        "Review the existing Debian application before switching to Snap"
                    )
            target, spec = await latest(store, settings, name, arch, identity)
            specs[name] = spec
            requirements = spec.requirements()
            if name != SYSTEM_SNAP:
                requirements.setdefault(SYSTEM_SNAP, set())
            for dep, tags in sorted(requirements.items()):
                await visit(dep)
                if tags:
                    available = (
                        specs[dep].content() if dep in specs else await daemon.content(local, dep)
                    )
                    if available is None or not tags <= available:
                        raise ValueError("A required content provider has different slots")
            desired = target.model_dump_json()
            owner = ResourceOwnership.CREATED if not observed else ResourceOwnership.MODIFIED
        path.remove(name)
        visited.add(name)
        resources.append(
            Resource(
                kind=SnapResource.SNAP,
                identity=name,
                before=old,
                after=desired,
                effect=effect,
                ownership=owner if name in selected else ResourceOwnership.SHARED,
                cleanup=False,
            )
        )

    for name in selected:
        await visit(name)
    labels = ", ".join(entries[name].title for name in selected)
    if action is SnapAction.CHECK_APPS:
        labels = ", ".join(
            f"{entries[name].title} ({current[name].version if name in current else 'absent'})"
            for name in selected
        )
    return Plan(
        summary=f"{labels} · {action.value}",
        resources=resources,
        warnings=warnings,
        outcome=Outcome.READY
        if any(row.before != row.after for row in resources)
        else Outcome.NO_CHANGES,
    )


async def preview(
    io: ThreadIO,
    settings: Settings,
    action: SnapAction,
    selection: Selection,
    context: PluginContext | None,
) -> Plan:
    try:
        async with (
            daemon.connection() as local,
            httpx.AsyncClient(timeout=settings.store_timeout, trust_env=False) as store,
        ):
            return await plan_selection(io, settings, action, selection, local, store, context)
    except FAILURES as failure:
        raise RuntimeError(
            "Snap preview could not verify snapd revisions and Store dependencies"
        ) from failure


async def readback(
    io: ThreadIO, settings: Settings, local: httpx.AsyncClient, plan: Plan
) -> Result:
    installed = await inventory(local)
    active, present_names = ({}, set()) if installed is None else installed
    checked = []
    for resource in plan.resources:
        item = active.get(resource.identity)
        expected = resource.after
        if item:
            actual = (await observation(io, settings, item)).model_dump_json()
            matches = actual == expected
        else:
            actual = None
            matches = expected is None and resource.identity not in present_names
        if matches:
            checked.append(resource.model_copy(update={"after": actual, "verified": True}))
    return Result(
        outcome=Outcome.COMPLETE if len(checked) == len(plan.resources) else Outcome.PARTIAL,
        message="Checked the installed snap identities and signed revisions.",
        resources=checked,
    )


async def apply(io: ThreadIO, settings: Settings, approval: Approval) -> None:
    if os.geteuid() != 0 or approval.action not in (
        SnapAction.INSTALL_APPS,
        SnapAction.UPDATE_APPS,
        SnapAction.REMOVE_APPS,
    ):
        raise ValueError("A reviewed administrative Snap action is required")
    protected(settings.executable, directory=False)
    async with (
        daemon.connection() as local,
        httpx.AsyncClient(timeout=settings.store_timeout, trust_env=False) as store,
    ):
        plan = await plan_selection(io, settings, approval.action, approval.selection, local, store)
        if plan != approval.plan or plan.outcome is not Outcome.READY:
            raise ValueError(
                "The platform, catalog release or installed state changed after confirmation"
            )
        completed: list[Resource] = []
        for row in plan.resources:
            if (
                completed
                and (
                    await readback(
                        io,
                        settings,
                        local,
                        Plan(summary="Completed revisions", resources=completed),
                    )
                ).outcome
                is not Outcome.COMPLETE
            ):
                raise ValueError("A shared revision changed during the operation")
            installed = await inventory(local)
            active, present_names = ({}, set()) if installed is None else installed
            item = active.get(row.identity)
            if row.identity in present_names and item is None:
                raise ValueError("The snap became inactive during the operation")
            current = None if item is None else await observation(io, settings, item)
            if (current.model_dump_json() if current else None) != row.before:
                raise ValueError("The installed revision changed during the operation")
            if row.before == row.after:
                completed.append(row)
                continue
            if row.effect is ResourceEffect.REMOVE:
                if current is None:
                    raise ValueError("The selected snap disappeared")
                await daemon.preserve_data(io, settings, local, current)
                installed = await inventory(local)
                item = None if installed is None else installed[0].get(current.name)
                if item is None or await observation(io, settings, item) != current:
                    raise ValueError("The snap changed while saving its data")
                await daemon.checked_tool(io, settings, "remove", current.name, transaction=True)
            else:
                if row.after is None:
                    raise ValueError("The confirmed Store revision is missing")
                desired = Revision.model_validate_json(row.after)
                command = [
                    "refresh" if current else "install",
                    "--no-wait",
                    "--channel=latest/stable",
                    f"--revision={desired.revision}",
                ]
                if current is None and desired.confinement == "classic":
                    command.append("--classic")
                command.append(desired.name)
                change = (
                    await daemon.checked_tool(io, settings, *command, transaction=True)
                ).strip()
                if not re.fullmatch(r"[1-9][0-9]*", change):
                    raise ValueError("Snapd returned an unknown change identity")
                await daemon.checked_tool(io, settings, "watch", change, transaction=True)
            completed.append(row)
        if (await readback(io, settings, local, plan)).outcome is not Outcome.COMPLETE:
            raise ValueError("Snapd readback differs from the confirmed plan")
