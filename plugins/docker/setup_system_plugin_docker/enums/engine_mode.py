from __future__ import annotations

from enum import StrEnum


class EngineMode(StrEnum):
    ROOTFUL = "rootful"
    ROOTLESS = "rootless"
