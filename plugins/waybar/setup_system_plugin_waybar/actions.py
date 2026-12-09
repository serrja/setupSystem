"""Build the configuration for Waybar's native modules."""

from __future__ import annotations

from pathlib import Path

from setup_system_plugin_linux.files.directories import user_directories

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import Inputs
from setup_system_plugin_waybar.configuration.settings import Settings
from setup_system_plugin_waybar.models.panel_configuration import PanelConfiguration


class PluginActions:
    def mode(self, path: Path) -> int:
        return 0o600

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Waybar settings.")
        directory = user_directories()["config"] / "waybar"
        panel = PanelConfiguration(
            layer="top",
            position="top",
            height=settings.compact_height if settings.compact else settings.panel_height,
            spacing=settings.spacing,
            modules_left=("hyprland/workspaces",),
            modules_center=("clock",),
            modules_right=("pulseaudio", "network", "backlight", "battery", "tray"),
        )
        css = (
            f"window#waybar {{ background-color: rgba(0, 0, 0, {settings.opacity:g}); "
            f"border-radius: {settings.rounding}px; }}\n"
        )
        return {
            directory / "config.jsonc": panel.model_dump_json(by_alias=True, indent=2).encode()
            + b"\n",
            directory / "style.css": css.encode(),
        }
