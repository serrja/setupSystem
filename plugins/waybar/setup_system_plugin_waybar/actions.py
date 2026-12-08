"""Waybar workstation configuration and Debian packages."""

from __future__ import annotations

from importlib.resources import files as package_files
from pathlib import Path

from setup_system_desktop_theme.palette import desktop_style
from setup_system_desktop_theme.rendering import desktop_context, render_desktop
from setup_system_plugin_linux.files.directories import user_directories

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import ActionServices, Inputs
from setup_system_plugin_waybar.configuration.defaults import EXECUTABLE
from setup_system_plugin_waybar.configuration.settings import Settings

FOLDER = Path(str(package_files("setup_system_plugin_waybar").joinpath("resources")))


class PluginActions(ActionServices):
    executable = str(EXECUTABLE)

    def mode(self, path: Path) -> int:
        return 0o700 if path.suffix in {".sh", ".py"} or path.name == "start-hyprland" else 0o600

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Waybar settings.")
        paths = user_directories()
        directory = paths["config"] / "hypr/setup-system"
        context = desktop_context(paths)
        style = desktop_style()
        context.update(
            panel_height=style.compact_panel_height if settings.compact else style.panel_height,
            opacity=settings.opacity,
            rounding=settings.rounding,
        )
        return {
            directory / name: render_desktop(FOLDER / "assets" / name, context)
            for name in ("waybar.json", "style.css", "panel.py", "brightness.sh")
        }
