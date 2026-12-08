from __future__ import annotations

from enum import StrEnum


class ResourceKind(StrEnum):
    BOOT = "boot"
    SERVICE = "service"
    TARGET = "systemd-target"
