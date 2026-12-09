"""Generate Hyprlock's native password field."""

from __future__ import annotations

from setup_system_plugin_hyprlock.configuration.settings import Settings


def lock_config(settings: Settings) -> bytes:
    return (
        f"background {{\n    color = rgb({settings.background})\n}}\n"
        "input-field {\n"
        f"    size = {settings.input_width}, {settings.input_height}\n"
        f"    outer_color = rgb({settings.outline})\n"
        f"    font_color = rgb({settings.foreground})\n"
        f"    fade_on_empty = {str(settings.fade_on_empty).lower()}\n"
        "    placeholder_text = Enter password\n"
        "}\n"
    ).encode()
