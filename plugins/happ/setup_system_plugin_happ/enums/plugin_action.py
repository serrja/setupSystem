from __future__ import annotations

from enum import StrEnum


class PluginAction(StrEnum):
    EXPORT_ROUTE = "export-route"
    FORGET_LOCAL = "forget-local"
    FORGET_OWNED_FILES = "forget-owned-files"
    SAVE_SUBSCRIPTION = "save-subscription"
    START_SYSTEM_SERVICE = "start-system-service"
    STOP_SYSTEM_SERVICE = "stop-system-service"
