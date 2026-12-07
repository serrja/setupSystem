"""Debian platform availability and package management capabilities."""

from __future__ import annotations

import anyio

from setup_plugin_debian.adapters.platform import current_target
from setup_system.sdk.plugins import ActionServices, Outcome, PluginContext, Result
from setup_system.sdk.settings import PluginSettings


class PluginActions(ActionServices):
    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        arch, supported = await anyio.to_thread.run_sync(current_target, self.io)
        status = "available" if supported else "unsupported platform"
        return Result(
            outcome=Outcome.NO_CHANGES if supported else Outcome.BLOCKED,
            message=f"Debian package integration ({arch}): {status}",
        )
