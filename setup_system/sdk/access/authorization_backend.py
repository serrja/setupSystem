"""Platform authorization contract and callback."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from pydantic import SecretBytes

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.models.authorization_challenge import AuthorizationChallenge
from setup_system.sdk.models.native_action import NativeAction
from setup_system.sdk.models.result import Result
from setup_system.sdk.models.user_paths import UserPaths

type Interaction = Callable[[AuthorizationChallenge], Awaitable[SecretBytes | None]]


class AuthorizationBackend(Protocol):
    def check(self, user: UserPaths) -> None: ...

    async def execute(
        self, action: NativeAction, interact: Interaction, settings: PluginSettings
    ) -> Result: ...
