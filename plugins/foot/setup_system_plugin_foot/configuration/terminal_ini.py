"""Generate Foot's native INI from its terminal settings and desktop palette."""

from __future__ import annotations

from configparser import ConfigParser
from io import StringIO

from setup_system_desktop_theme.palette import desktop_style, palette
from setup_system_plugin_foot.configuration.defaults import WINDOW_PADDING

_REGULAR = ("surface1", "red", "green", "yellow", "green", "mauve", "teal", "subtext1")
_BRIGHT = ("surface2", "red", "green", "yellow", "green", "mauve", "teal", "subtext0")


def terminal_ini(font_size: int) -> bytes:
    style = desktop_style()
    colors = palette()
    config = ConfigParser(interpolation=None)
    config["main"] = {
        "font": (
            f"{style.fonts.family}:size={font_size},{style.fonts.emoji_fallback}:size={font_size}"
        ),
        "pad": WINDOW_PADDING,
    }
    config["colors"] = {
        "background": colors["base"][1:],
        "foreground": colors["text"][1:],
        **{f"regular{index}": colors[name][1:] for index, name in enumerate(_REGULAR)},
        **{f"bright{index}": colors[name][1:] for index, name in enumerate(_BRIGHT)},
    }
    with StringIO() as output:
        config.write(output, space_around_delimiters=False)
        return output.getvalue().encode()
