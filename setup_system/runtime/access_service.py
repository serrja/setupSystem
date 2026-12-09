"""Verify the permissions before calling a platform authorization provider."""

from __future__ import annotations

from collections.abc import Iterable

from setup_system.runtime.errors import (
    ERROR_AUTHORIZATION_UNAVAILABLE,
    ERROR_DECLARED_PERMISSION_REQUIRED,
)
from setup_system.sdk.access import AuthorizationBackend, Interaction, NativeAction, Permission
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors import SetupError
from setup_system.sdk.models.result import Result
from setup_system.sdk.paths import UserPaths


class AccessService:
    def __init__(self, backend: AuthorizationBackend | None, user: UserPaths) -> None:
        self.backend = backend
        self.user = user

    def check(self, granted: Iterable[Permission], requested: Iterable[Permission]) -> None:
        required = frozenset(requested)
        if not required <= frozenset(granted):
            raise SetupError(ERROR_DECLARED_PERMISSION_REQUIRED)
        if Permission.ROOT in required:
            if self.backend is None:
                raise SetupError(ERROR_AUTHORIZATION_UNAVAILABLE)
            self.backend.check(self.user)

    async def execute(
        self, action: NativeAction, interact: Interaction, settings: PluginSettings | None
    ) -> Result:
        if self.backend is None or settings is None:
            raise SetupError(ERROR_AUTHORIZATION_UNAVAILABLE)
        self.backend.check(action.user)
        return await self.backend.execute(action, interact, settings)
