from __future__ import annotations

from enum import StrEnum


class LoginState(StrEnum):
    DIFFERENT = "different"
    REVIEW_STORAGE = "review-storage"
    VERIFIED = "verified"
