from __future__ import annotations

from enum import StrEnum

from setup_system.sdk.processes.models import CancellationPolicy as CancellationPolicy


class ActionMode(StrEnum):
    AUTHENTICATED_CHECK = "authenticated_check"
    MUTATION = "mutation"
    READ_ONLY = "read_only"
    MANUAL = "manual"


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


class EventPhase(StrEnum):
    PLANNED = "planned"
    PREPARED = "prepared"
    APPLIED = "applied"
    VERIFIED = "verified"
    UNRESOLVED = "unresolved"
    BLOCKED = "blocked"


class EventLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
