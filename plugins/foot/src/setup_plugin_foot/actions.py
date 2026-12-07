"""Foot workstation configuration and Debian packages."""

from __future__ import annotations

from importlib.resources import files as package_files
from pathlib import Path

from setup_plugin_linux.files.directories import user_directories
from setup_system_desktop_theme.palette import desktop_style
from setup_system_desktop_theme.rendering import desktop_context, render_desktop

from setup_plugin_foot.models import Settings
from setup_system.sdk.plugins import ActionServices, Inputs
from setup_system.sdk.settings import PluginSettings

FOLDER = Path(str(package_files("setup_plugin_foot").joinpath("resources")))


class PluginActions(ActionServices):
    executable = "/usr/bin/foot"

    package_folder = FOLDER

    def mode(self, path: Path) -> int:
        return 0o700 if path.suffix in {".sh", ".py"} or path.name == "start-hyprland" else 0o600

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Foot settings.")
        paths = user_directories()
        directory = paths["config"] / "hypr/setup-system"
        context = desktop_context(paths)
        fonts = dict(desktop_style().fonts.model_dump())
        fonts["terminal_size"] = settings.font_size
        context["fonts"] = fonts
        return {directory / "foot.ini": render_desktop(FOLDER / "assets/foot.ini", context)}
