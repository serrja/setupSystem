"""Package transactions offered by the Debian capability provider."""

from __future__ import annotations

from enum import StrEnum


class ServiceAction(StrEnum):
    START = "start-system-service"
    STOP = "stop-system-service"


class PackageAction(StrEnum):
    REMOVE_RETIRED = "remove-retired-package"


class PackageResource(StrEnum):
    PACKAGE = "package"
    SERVICE = "service"
