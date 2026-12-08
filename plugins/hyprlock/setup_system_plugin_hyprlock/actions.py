"""Hyprlock workstation configuration and Debian packages."""

from __future__ import annotations

from pathlib import Path

from setup_system_plugin_linux.files.directories import user_directories

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import ActionServices, Inputs
from setup_system_plugin_hyprlock.configuration.defaults import EXECUTABLE
from setup_system_plugin_hyprlock.configuration.lock_config import lock_config
from setup_system_plugin_hyprlock.configuration.settings import Settings


class PluginActions(ActionServices):
    executable = str(EXECUTABLE)

    def mode(self, path: Path) -> int:
        return 0o700 if path.suffix in {".sh", ".py"} or path.name == "start-hyprland" else 0o600

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Hyprlock settings.")
        paths = user_directories()
        directory = paths["config"] / "hypr/setup-system"
        return {directory / "hyprlock.conf": lock_config(settings.fade_on_empty)}
