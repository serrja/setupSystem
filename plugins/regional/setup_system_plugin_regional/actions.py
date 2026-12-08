"""Independent Debian locale, console keyboard and timezone actions."""

from __future__ import annotations

import asyncio
from importlib.resources import files as package_files
from pathlib import Path
from zoneinfo import available_timezones

from setup_system_debian_platform import xkb
from setup_system_debian_platform.native import (
    current_boot_identity,
    current_target,
    run_native_play,
)

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import (
    ActionServices,
    Inputs,
    LifecycleAction,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceOwnership,
    Result,
    Values,
    run_sync,
)
from setup_system.sdk.plugins.delegation import delegated_plan
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system import CapabilityRequest
from setup_system_plugin_regional.enums import PluginAction, ResourceKind
from setup_system_plugin_regional.models import Confirmation, Keyboard, Locale, Timezone
from setup_system_plugin_regional.types.regional_kind import RegionalKind

from . import regional

FOLDER = Path(str(package_files("setup_system_plugin_regional").joinpath("resources")))

SETTINGS = ("locale", "keyboard", "timezone")


async def platform_facts(context: PluginContext | None, detail: str = "target") -> Values:
    if context is None:
        raise ValueError("The action requires a selected platform provider")
    return await context.inspect_provider(
        CapabilityRequest(
            capability="system.platform", step_key="platform", payload={"detail": detail}
        )
    )


def choices(provider: str) -> list[str] | None:
    if provider == "timezone":
        return sorted(available_timezones())
    if provider == "locale":
        if not regional.SUPPORTED.is_file():
            return ["C.UTF-8"]
        return sorted(
            {
                "C.UTF-8",
                *(
                    line.split()[0]
                    for line in regional.SUPPORTED.read_text().splitlines()
                    if line.endswith(".UTF-8 UTF-8")
                ),
            }
        )
    if provider == "keyboard":
        return xkb.keyboard_layouts()
    raise ValueError(f"Unknown regional choice provider {provider}")


def change(io: ThreadIO, action_id: str, inputs: Inputs, boot: str) -> Confirmation:
    setting: RegionalKind
    if action_id == PluginAction.TIMEZONE and isinstance(inputs, Timezone):
        setting, values = "timezone", [inputs.value]
    elif action_id == PluginAction.LOCALE and isinstance(inputs, Locale):
        setting, values = "locale", [inputs.value]
    elif action_id == PluginAction.KEYBOARD and isinstance(inputs, Keyboard):
        setting, values = "keyboard", inputs.layouts
    else:
        raise ValueError("Select an independent regional setting.")
    value = regional.validate(io, setting, ",".join(values))
    available = choices(setting)
    if available is None or len(set(values)) != len(values) or not set(values).issubset(available):
        raise ValueError("Selected value is no longer available.")
    return Confirmation(setting=setting, value=value, before=regional.actual(setting), boot=boot)


def prepare(io: ThreadIO, action_id: str, inputs: Inputs, boot: str) -> Plan:
    request = change(io, action_id, inputs, boot)
    return Plan(
        summary=f"Set {request.setting} to {request.value}.",
        resources=[
            Resource(
                kind=ResourceKind.REGIONAL_SETTING,
                identity=request.setting,
                before=request.before,
                after=request.value,
                ownership=ResourceOwnership.MODIFIED,
            ),
            Resource(
                kind=ResourceKind.BOOT,
                identity=request.boot,
                ownership=ResourceOwnership.PREEXISTING,
            ),
        ],
        outcome=Outcome.NO_CHANGES
        if regional.equivalent(request.setting, request.before, request.value)
        else Outcome.READY,
    )


class PluginActions(ActionServices):
    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str] | None:
        rows = await run_sync(choices, provider)
        if rows is None:
            return None
        return [item for item in rows if query.casefold() in item.casefold()] or None

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        facts = await asyncio.gather(*(run_sync(regional.actual, setting) for setting in SETTINGS))
        return Result(
            outcome=Outcome.READY,
            message=", ".join(
                f"{k}={v or 'unknown'}" for k, v in zip(SETTINGS, facts, strict=True)
            ),
        )

    async def plan(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        if action_id in (LifecycleAction.INSTALL, LifecycleAction.UPDATE):
            if context is None:
                raise ValueError("Package planning requires a provider")
            return await delegated_plan(action_id, inputs, context)
        facts = await platform_facts(context)
        boot = facts.get("boot")
        if facts.get("supported") is not True or not isinstance(boot, str):
            return Plan(outcome=Outcome.BLOCKED, summary="Regional changes require Debian 13.")
        return await run_sync(prepare, self.io, action_id, inputs, boot)

    async def verify(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        row = plan.resource(ResourceKind.REGIONAL_SETTING)
        value = await run_sync(regional.actual, row.identity)
        verified = (
            len(plan.resources) == 2
            and plan.resource(ResourceKind.BOOT).identity
            == (await platform_facts(context)).get("boot")
            and row.after is not None
            and regional.equivalent(row.identity, value, row.after)
        )
        return Result.observed(
            outcome=Outcome.CHANGED if verified else Outcome.PARTIAL,
            message=f"Observed {row.identity}: {value or 'unknown'}.",
            resources=plan.resources,
        )


def apply_native(
    io: ThreadIO, action_id: str, settings: PluginSettings, inputs: Inputs, plan: Plan
) -> None:
    if not current_target(io)[1]:
        raise ValueError("Regional changes require Debian 13.")
    request = change(io, action_id, inputs, current_boot_identity(io))
    if (
        request.before != plan.resource(ResourceKind.REGIONAL_SETTING).before
        or request.boot != plan.resource(ResourceKind.BOOT).identity
    ):
        raise ValueError("The regional setting or boot identity changed.")
    run_native_play(io, "regional", "configure.yml", request.model_dump(mode="json"), "sudo")
