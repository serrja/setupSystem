from __future__ import annotations

from enum import StrEnum


class CancellationPolicy(StrEnum):
    TERMINATE = "terminate"
    SAFE_BOUNDARY = "safe_boundary"
