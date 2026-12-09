"""Debian platform availability and package management capabilities."""

from __future__ import annotations

import anyio

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import Outcome, PluginContext, Result
from setup_system.sdk.plugins.context import require_context
from setup_system_plugin_debian.adapters.platform import current_target


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        arch, supported = await anyio.to_thread.run_sync(
            current_target, require_context(self.context).io
        )
        status = "available" if supported else "unsupported platform"
        return Result(
            outcome=Outcome.NO_CHANGES if supported else Outcome.BLOCKED,
            message=f"Debian package integration ({arch}): {status}",
        )
