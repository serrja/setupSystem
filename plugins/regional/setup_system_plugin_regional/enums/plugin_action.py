from __future__ import annotations

from enum import StrEnum


class PluginAction(StrEnum):
    KEYBOARD = "keyboard"
    LOCALE = "locale"
    TIMEZONE = "timezone"
