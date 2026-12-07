from __future__ import annotations

from enum import StrEnum


class AccountAction(StrEnum):
    STATUS = "status"
    LOGIN = "login"
    LOGOUT = "logout"


class LoginState(StrEnum):
    DIFFERENT = "different"
    REVIEW_STORAGE = "review-storage"
    VERIFIED = "verified"
