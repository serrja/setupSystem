from __future__ import annotations

from enum import StrEnum


class SnapKind(StrEnum):
    APP = "app"
    BASE = "base"
    OS = "os"
    SNAPD = "snapd"
