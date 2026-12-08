from __future__ import annotations

from enum import StrEnum


class ServiceAction(StrEnum):
    START = "start-system-service"
    STOP = "stop-system-service"
