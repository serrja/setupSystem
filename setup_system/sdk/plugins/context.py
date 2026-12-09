"""Dependencies for the current plugin call."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from pydantic import SecretStr

from setup_system.sdk._validation import Values
from setup_system.sdk.access.secret_reader import SecretReader
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors.catalog import SecretUnavailableError
from setup_system.sdk.models import Action, Plan, StepPlan
from setup_system.sdk.models.capability_request import CapabilityRequest
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.paths import AppPaths, UserPaths
from setup_system.sdk.processes.thread import ThreadIO


class ProviderCalls(Protocol):
    async def inspect(self, request: CapabilityRequest) -> Values: ...

    async def plan(self, request: CapabilityRequest) -> StepPlan: ...

    async def plan_declared(
        self, action_id: str, inputs: Inputs, context: PluginContext
    ) -> Plan: ...


class PluginContext:
    def __init__(
        self,
        plugin_id: str,
        user: UserPaths,
        paths: AppPaths,
        io: ThreadIO,
        providers: ProviderCalls,
        action: Action | None = None,
        *,
        secrets: SecretReader | None = None,
        settings: PluginSettings | None = None,
        settings_path: Path | None = None,
    ) -> None:
        self.plugin_id = plugin_id
        self.user = user
        self.paths = paths
        self.io = io
        self.providers = providers
        self.action = action
        self._secrets = secrets
        self.settings = settings
        self.settings_path = settings_path

    async def read_secret(self, reference: UUID) -> SecretStr:
        if self._secrets is None:
            raise SecretUnavailableError()
        return await self._secrets(reference)

    async def inspect_provider(self, request: CapabilityRequest) -> Values:
        return await self.providers.inspect(request)

    async def plan_provider(self, request: CapabilityRequest) -> StepPlan:
        return await self.providers.plan(request)

    async def plan_declared(self, action_id: str, inputs: Inputs) -> Plan:
        return await self.providers.plan_declared(action_id, inputs, self)


def require_context(context: PluginContext | None) -> PluginContext:
    if context is None:
        from setup_system.sdk.errors.catalog import ERROR_PLUGIN_CONTEXT_REQUIRED, SetupError

        raise SetupError(ERROR_PLUGIN_CONTEXT_REQUIRED)
    return context


if TYPE_CHECKING:
    from setup_system.sdk.plugins.registry import PluginDefinition

type Plugin = Callable[[PluginContext | None], PluginDefinition]
