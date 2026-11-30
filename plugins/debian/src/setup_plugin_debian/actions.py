"""Debian platform availability and package management capabilities."""

import anyio
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Result
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.services import ActionServices

from setup_plugin_debian.adapters.platform import current_target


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
