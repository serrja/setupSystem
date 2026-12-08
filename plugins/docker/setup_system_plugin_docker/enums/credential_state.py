from __future__ import annotations

from enum import StrEnum


class CredentialState(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    MANUAL = "manual"
