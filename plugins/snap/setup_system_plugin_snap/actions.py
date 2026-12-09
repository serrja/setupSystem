"""Manage the Debian snapd runtime and selected applications from the approved Store catalog."""

from __future__ import annotations

import anyio
from setup_system_debian_platform.native import NativeOperation, run_native_operation

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors.choices import UnknownChoiceProviderError
from setup_system.sdk.plugins import (
    Inputs,
    LifecycleAction,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceOwnership,
    Result,
)
from setup_system.sdk.plugins.context import require_context
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_snap import daemon
from setup_system_plugin_snap import integration_actions as actions
from setup_system_plugin_snap.adapters.removal_guard import require_empty
from setup_system_plugin_snap.catalog import catalog
from setup_system_plugin_snap.configuration.settings import Settings
from setup_system_plugin_snap.enums import SnapAction, SnapResource
from setup_system_plugin_snap.models.selection import Selection


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    async def observe_inventory(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        current = await self.inspect(settings)
        if current.outcome is not Outcome.NO_CHANGES:
            return current
        return Result.observed(
            outcome=Outcome.NO_CHANGES if current.resources == plan.resources else Outcome.PARTIAL,
            message="Checked the installed Snap revision inventory.",
            resources=current.resources,
        )

    async def preview_apps(
        self,
        action: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        if not isinstance(inputs, Selection) or not isinstance(settings, Settings):
            raise ValueError("Select applications from the approved catalog")
        return await actions.preview(
            require_context(self.context).io, settings, SnapAction(action), inputs, context
        )

    async def observe_apps(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Snap settings")
        async with daemon.connection() as local:
            return await actions.readback(require_context(self.context).io, settings, local, plan)

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str] | None:
        if provider != "applications":
            raise UnknownChoiceProviderError(provider)
        if not isinstance(settings, Settings):
            raise ValueError("Expected Snap settings")
        return [
            k
            for k, v in catalog(settings.catalog_entries).items()
            if query.casefold() in (k + " " + v.title).casefold()
        ] or None

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        try:
            async with daemon.connection() as local:
                items = await daemon.installed(local, all_revisions=True)
            if items is None:
                return Result(outcome=Outcome.NO_CHANGES, message="No snaps are installed")
            resources = [
                Resource(
                    kind=SnapResource.REVISION,
                    identity=f"{item.name}@{item.revision}",
                    before=item.version,
                    after=item.version,
                    ownership=ResourceOwnership.PREEXISTING,
                )
                for item in items
            ]
            return Result(
                outcome=Outcome.NO_CHANGES,
                message=f"{len(items)} installed revision(s).",
                resources=resources,
            )
        except actions.FAILURES as failure:
            raise RuntimeError("Could not inspect snapd's installed revisions") from failure

    async def plan(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        if action_id in (LifecycleAction.CHECK, SnapAction.LIST_INSTALLED):
            result = await self.inspect(settings)
            return Plan(outcome=result.outcome, summary=result.message, resources=result.resources)
        if action_id == LifecycleAction.UNINSTALL and context:
            proposal = await require_context(context).plan_declared(action_id, inputs)
            if any(r.identity == "snapd" and r.before for r in proposal.resources):
                await anyio.to_thread.run_sync(require_empty)
            return proposal
        return await require_context(context).plan_declared(action_id, inputs)


def apply_native(
    io: ThreadIO, action_id: str, settings: PluginSettings, inputs: Inputs, plan: Plan
) -> None:
    if isinstance(inputs, Selection):
        approval = actions.Approval(action=SnapAction(action_id), selection=inputs, plan=plan)
        run_native_operation(
            io, NativeOperation.SNAP, {"approval": approval.model_dump(mode="json")}
        )
        return
    raise ValueError("Package operations require their confirmed provider step")
