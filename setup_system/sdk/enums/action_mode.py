from __future__ import annotations

from enum import StrEnum


class ActionMode(StrEnum):
    AUTHENTICATED_CHECK = "authenticated_check"
    MUTATION = "mutation"
    READ_ONLY = "read_only"
    MANUAL = "manual"
