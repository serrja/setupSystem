from __future__ import annotations

from enum import StrEnum


class DockerResource(StrEnum):
    CONTEXT = "docker-context"
    IMAGE = "docker-image"
    SERVICE = "service"
