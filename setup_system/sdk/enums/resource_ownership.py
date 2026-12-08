from __future__ import annotations

from enum import StrEnum


class ResourceOwnership(StrEnum):
    CREATED = "created"
    MODIFIED = "modified"
    PREEXISTING = "preexisting"
    SHARED = "shared"
