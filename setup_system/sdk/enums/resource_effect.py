from __future__ import annotations

from enum import StrEnum


class ResourceEffect(StrEnum):
    ENSURE = "ensure"
    REMOVE = "remove"
