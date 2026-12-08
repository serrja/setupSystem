from __future__ import annotations

from enum import StrEnum


class Outcome(StrEnum):
    NOT_APPLIED = "not_applied"
    NO_CHANGES = "no_changes"
    READY = "ready"
    CHANGED = "changed"
    COMPLETE = "complete"
    NEEDS_USER_ACTION = "needs_user_action"
    NEEDS_REBOOT = "needs_reboot"
    CANCELLED = "cancelled"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    FAILED = "failed"
    UNKNOWN_OUTCOME = "unknown_outcome"
