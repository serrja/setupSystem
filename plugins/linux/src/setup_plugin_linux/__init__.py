"""Linux system services for setup-system."""

from __future__ import annotations

import sys

from setup_system.sdk.plugins import ActionServices, PluginContext, PluginDefinition
from setup_system.sdk.settings import PluginSettings


class Settings(PluginSettings):
    """Settings for this extension."""


def definition(context: PluginContext | None = None) -> PluginDefinition:
    if sys.platform != "linux":
        raise RuntimeError("Linux capabilities are unavailable on this operating system")
    from .authorization import LinuxAuthorization

    return PluginDefinition(
        name="Linux",
        settings_model=Settings,
        services=ActionServices(context),
        authorization=LinuxAuthorization(),
    )


__all__ = ["definition"]
