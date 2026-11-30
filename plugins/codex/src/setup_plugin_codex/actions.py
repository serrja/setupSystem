"""Manage official Codex binaries, scoped configuration, and reviewed instructions."""

import os

from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.runtime.bindings import ActionCall
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.services import ActionServices

from setup_plugin_codex.account import program
from setup_plugin_codex.models import Settings

from . import client


class PluginActions(ActionServices):
    executable = "/usr/bin/codex"

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        present = await run_sync(lambda: os.access(program(), os.X_OK))
        return Result(
            outcome=Outcome.NO_CHANGES,
            message="Codex available" if present else "Codex executable unavailable",
        )

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str]:
        if (
            provider not in {"models", "efforts"}
            or not isinstance(settings, Settings)
            or not program().is_file()
        ):
            return []
        values = await client.models(self.io, program())
        options = list(values) if provider == "models" else values.get(settings.model or "", [])
        return [o for o in options if query.casefold() in o.casefold()][:64]


async def mcp(call: ActionCall[Settings, Inputs]) -> Plan:
    return Plan(
        outcome=Outcome.NEEDS_USER_ACTION,
        summary="Review a single server's source and permissions. Use codex mcp add in its native "
        "terminal, then verify with codex mcp list.",
    )


async def skills(call: ActionCall[Settings, Inputs]) -> Plan:
    return Plan(
        outcome=Outcome.NEEDS_USER_ACTION,
        summary="Choose the specific skill in the official client's skill manager, review its "
        "source, and enable it for the intended scope.",
    )
