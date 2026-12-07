from __future__ import annotations

from enum import StrEnum


class PluginAction(StrEnum):
    ACTIVATE_LOGIN = "activate-login"


class ResourceKind(StrEnum):
    BOOT = "boot"
    SERVICE = "service"
    TARGET = "systemd-target"
