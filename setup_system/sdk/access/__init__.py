"""Portable permission checks and the system authorization interface."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from typing import Protocol
from uuid import UUID

from pydantic import SecretBytes

from setup_system.sdk._permissions import Permission
from setup_system.sdk._validation import ActionId, Identifier, Inputs
from setup_system.sdk.paths import UserPaths
from setup_system.sdk.plugins.results import Result, StepPlan

from .secrets import SecretUnavailableError, read_secret, store_secret


class AuthorizationChallenge(Inputs):
    prompt: str


class NativeAction(Inputs):
    operation_id: UUID
    plugin_id: Identifier
    action_id: ActionId
    user: UserPaths
    step: StepPlan


type Interaction = Callable[[AuthorizationChallenge], Awaitable[SecretBytes | None]]


class AuthorizationBackend(Protocol):
    def check(self, user: UserPaths) -> None: ...

    async def execute(self, action: NativeAction, interact: Interaction) -> Result: ...


class AccessService:
    def __init__(self, backend: AuthorizationBackend | None, user: UserPaths) -> None:
        self.backend = backend
        self.user = user

    def check(self, granted: Iterable[Permission], requested: Iterable[Permission]) -> None:
        required = frozenset(requested)
        if not required <= frozenset(granted):
            raise PermissionError("The action exceeds its declared permissions")
        if Permission.ROOT in required:
            if self.backend is None:
                raise PermissionError("Install and enable a system authorization provider")
            self.backend.check(self.user)

    async def execute(self, action: NativeAction, interact: Interaction) -> Result:
        if self.backend is None:
            raise PermissionError("Install and enable a system authorization provider")
        self.backend.check(action.user)
        return await self.backend.execute(action, interact)


__all__ = [
    "AccessService",
    "AuthorizationBackend",
    "AuthorizationChallenge",
    "Interaction",
    "NativeAction",
    "Permission",
    "SecretUnavailableError",
    "read_secret",
    "store_secret",
]
