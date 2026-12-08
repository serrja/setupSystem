from __future__ import annotations

from enum import StrEnum


class DockerAction(StrEnum):
    START_SYSTEM_SERVICE = "start-system-service"
    STOP_SYSTEM_SERVICE = "stop-system-service"
    CREATE_CONTEXT = "create-context"
    REMOVE_OWNED_CONTEXTS = "remove-owned-contexts"
    START_SERVICE = "start-service"
    STOP_SERVICE = "stop-service"
    LOGIN = "login"
    LOGOUT = "logout"
    SETUP_MODE = "setup-mode"
    PRUNE = "prune"
