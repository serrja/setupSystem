"""Dependencies for the current plugin call."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

from setup_system.sdk._validation import Values
from setup_system.sdk.paths import AppPaths, UserPaths
from setup_system.sdk.plugins.definitions import Action
from setup_system.sdk.plugins.results import StepPlan
from setup_system.sdk.processes.thread import ThreadIO
from setup_system.sdk.system.providers import CapabilityRequest


class ProviderCalls(Protocol):
    async def inspect(self, request: CapabilityRequest) -> Values: ...

    async def plan(self, request: CapabilityRequest) -> StepPlan: ...


class PluginContext:
    def __init__(
        self,
        plugin_id: str,
        user: UserPaths,
        paths: AppPaths,
        io: ThreadIO,
        providers: ProviderCalls,
        action: Action | None = None,
    ) -> None:
        self.plugin_id = plugin_id
        self.user = user
        self.paths = paths
        self.io = io
        self.providers = providers
        self.action = action

    async def inspect_provider(self, request: CapabilityRequest) -> Values:
        return await self.providers.inspect(request)

    async def plan_provider(self, request: CapabilityRequest) -> StepPlan:
        return await self.providers.plan(request)


if TYPE_CHECKING:
    from setup_system.sdk.plugins.registry import PluginDefinition

type Plugin = Callable[[PluginContext | None], PluginDefinition]
