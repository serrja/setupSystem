"""Public platform authorization contract."""

from __future__ import annotations

from setup_system.sdk._permissions import Permission
from setup_system.sdk.models.authorization_challenge import AuthorizationChallenge
from setup_system.sdk.models.native_action import NativeAction

from .authorization_backend import AuthorizationBackend, Interaction
from .secrets import SecretUnavailableError, read_secret, store_secret

__all__ = (
    "AuthorizationBackend",
    "AuthorizationChallenge",
    "Interaction",
    "NativeAction",
    "Permission",
    "SecretUnavailableError",
    "read_secret",
    "store_secret",
)
