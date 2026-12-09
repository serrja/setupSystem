"""Manage official Codex binaries, scoped configuration, and reviewed instructions."""

from __future__ import annotations

import os

import anyio

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors.choices import UnknownChoiceProviderError
from setup_system.sdk.plugins import (
    ActionCall,
    Inputs,
    Outcome,
    Plan,
    PluginContext,
    Result,
    bounded,
)
from setup_system.sdk.plugins.context import require_context
from setup_system_plugin_codex.configuration.settings import Settings

from . import client


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        present = await anyio.to_thread.run_sync(
            lambda: isinstance(settings, Settings) and os.access(settings.executable, os.X_OK)
        )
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
            raise UnknownChoiceProviderError(provider)
        if not isinstance(settings, Settings) or not settings.executable.is_file():
            raise ValueError("Install the Codex CLI to query available models")
        values = await client.models(require_context(self.context).io, settings.executable)
        if values is None:
            return None
        options = list(values) if provider == "models" else values.get(settings.model or "", [])
        return [option for option in options if query.casefold() in option.casefold()] or None


@bounded
def check(call: ActionCall[Settings, Inputs]) -> Plan:
    path = call.settings.executable
    if not os.access(path, os.X_OK):
        return Plan(outcome=Outcome.BLOCKED, summary="Codex executable unavailable")
    result = call.io.command([str(path), "--version"], check=False)
    available = result.returncode == 0 and bool(result.stdout.strip())
    return Plan(
        outcome=Outcome.NO_CHANGES if available else Outcome.BLOCKED,
        summary="Codex CLI verified" if available else "Codex version unavailable",
    )
