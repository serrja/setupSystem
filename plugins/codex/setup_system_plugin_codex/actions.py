"""Manage official Codex binaries, scoped configuration, and reviewed instructions."""

from __future__ import annotations

import os

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import (
    ActionCall,
    ActionServices,
    Inputs,
    Outcome,
    Plan,
    PluginContext,
    Result,
    run_sync,
)
from setup_system_plugin_codex.account import program
from setup_system_plugin_codex.configuration.defaults import EXECUTABLE
from setup_system_plugin_codex.configuration.settings import Settings

from . import client


class PluginActions(ActionServices):
    executable = str(EXECUTABLE)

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
    ) -> list[str] | None:
        if provider not in {"models", "efforts"}:
            raise ValueError(f"Unknown Codex choice provider {provider}")
        if not isinstance(settings, Settings) or not program().is_file():
            raise ValueError("Install the Codex CLI to query available models")
        values = await client.models(self.io, program())
        if values is None:
            return None
        options = list(values) if provider == "models" else values.get(settings.model or "", [])
        return [option for option in options if query.casefold() in option.casefold()] or None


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
