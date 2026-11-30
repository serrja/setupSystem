"""Hyprlock workstation configuration and Debian packages."""

from __future__ import annotations

from importlib.resources import files as package_files
from pathlib import Path

from setup_system_desktop_theme.rendering import desktop_context, render_desktop
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.operations.files.directories import user_directories
from setup_system_sdk.runtime.services import ActionServices

from setup_plugin_hyprlock.models import Settings

FOLDER = Path(str(package_files("setup_plugin_hyprlock").joinpath("resources")))


class PluginActions(ActionServices):
    executable = "/usr/bin/hyprlock"

    package_folder = FOLDER

    def mode(self, path: Path) -> int:
        return 0o700 if path.suffix in {".sh", ".py"} or path.name == "start-hyprland" else 0o600

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Hyprlock settings.")
        paths = user_directories()
        directory = paths["config"] / "hypr/setup-system"
        context = desktop_context(paths)
        context["fade_on_empty"] = "true" if settings.fade_on_empty else "false"
        return {
            directory / "hyprlock.conf": render_desktop(FOLDER / "assets/hyprlock.conf", context)
        }
