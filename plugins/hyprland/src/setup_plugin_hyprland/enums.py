from __future__ import annotations

from enum import StrEnum


class PluginAction(StrEnum):
    SAVE_MONITOR = "save-monitor"
    TEST_MONITOR = "test-monitor"


class ResourceKind(StrEnum):
    DISPLAY = "display"
