"""Generate Foot's native INI from validated terminal preferences."""

from __future__ import annotations

from configparser import ConfigParser
from io import StringIO

from setup_system_plugin_foot.configuration.settings import Settings


def terminal_ini(settings: Settings) -> bytes:
    config = ConfigParser(interpolation=None)
    config["main"] = {
        "font": f"{settings.font}:size={settings.font_size}",
        "pad": f"{settings.horizontal_padding}x{settings.vertical_padding}",
    }
    config["colors"] = {"background": settings.background, "foreground": settings.foreground}
    with StringIO() as output:
        config.write(output, space_around_delimiters=False)
        return output.getvalue().encode()
