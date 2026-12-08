from __future__ import annotations

from enum import StrEnum


class EventPhase(StrEnum):
    PLANNED = "planned"
    PREPARED = "prepared"
    APPLIED = "applied"
    VERIFIED = "verified"
    UNRESOLVED = "unresolved"
    BLOCKED = "blocked"
