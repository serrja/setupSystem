from __future__ import annotations

from enum import StrEnum


class EncryptionState(StrEnum):
    ENCRYPTED = "encrypted"
    LOCKED = "locked"
    UNKNOWN = "unknown"
