"""Independent Debian locale, console keyboard and timezone actions."""

from __future__ import annotations

import asyncio
from zoneinfo import available_timezones

import anyio
from setup_system_debian_platform import xkb
from setup_system_debian_platform.native import (
    NativeOperation,
    current_boot_identity,
    current_target,
    run_native_operation,
)

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors import SetupError
from setup_system.sdk.errors.catalog import ERROR_PLATFORM_CONTEXT_UNAVAILABLE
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
    Values,
)
from setup_system.sdk.plugins.context import require_context
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system import CapabilityRequest
from setup_system_plugin_regional.enums import PluginAction, ResourceKind
from setup_system_plugin_regional.models import Confirmation, Keyboard, Locale, Timezone
from setup_system_plugin_regional.native_errors import (
    ERROR_CHANGE_STALE,
    ERROR_NATIVE_AUTHORIZATION_REQUIRED,
    ERROR_SELECTION_INVALID,
)
from setup_system_plugin_regional.types.regional_kind import RegionalKind

from . import regional

SETTINGS = ("locale", "keyboard", "timezone")


async def platform_facts(context: PluginContext | None, detail: str = "target") -> Values:
    if context is None:
        raise SetupError(ERROR_PLATFORM_CONTEXT_UNAVAILABLE)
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
    raise UnknownChoiceProviderError(provider)


def change(io: ThreadIO, action_id: str, inputs: Inputs, boot: str) -> Confirmation:
    setting: RegionalKind
    if action_id == PluginAction.TIMEZONE and isinstance(inputs, Timezone):
        setting, values = "timezone", [inputs.value]
    elif action_id == PluginAction.LOCALE and isinstance(inputs, Locale):
        setting, values = "locale", [inputs.value]
    elif action_id == PluginAction.KEYBOARD and isinstance(inputs, Keyboard):
        setting, values = "keyboard", inputs.layouts
    else:
        raise SetupError(ERROR_SELECTION_INVALID)
    value = regional.validate(io, setting, ",".join(values))
    available = choices(setting)
    if available is None or len(set(values)) != len(values) or not set(values).issubset(available):
        raise SetupError(ERROR_SELECTION_INVALID)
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


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str] | None:
        rows = await anyio.to_thread.run_sync(choices, provider)
        if rows is None:
            return None
        return [item for item in rows if query.casefold() in item.casefold()] or None

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        facts = await asyncio.gather(
            *(anyio.to_thread.run_sync(regional.actual, setting) for setting in SETTINGS)
        )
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
                raise SetupError(ERROR_PLATFORM_CONTEXT_UNAVAILABLE)
            return await context.plan_declared(action_id, inputs)
        facts = await platform_facts(context)
        boot = facts.get("boot")
        if facts.get("supported") is not True or not isinstance(boot, str):
            return Plan(outcome=Outcome.BLOCKED, summary="Regional changes require Debian 13.")
        return await anyio.to_thread.run_sync(
            prepare, require_context(self.context).io, action_id, inputs, boot
        )

    async def verify(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        row = plan.resource(ResourceKind.REGIONAL_SETTING)
        value = await anyio.to_thread.run_sync(regional.actual, row.identity)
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
        raise SetupError(ERROR_NATIVE_AUTHORIZATION_REQUIRED)
    request = change(io, action_id, inputs, current_boot_identity(io))
    if (
        request.before != plan.resource(ResourceKind.REGIONAL_SETTING).before
        or request.boot != plan.resource(ResourceKind.BOOT).identity
    ):
        raise SetupError(ERROR_CHANGE_STALE)
    run_native_operation(io, NativeOperation.REGIONAL, request.model_dump(mode="json"))
