"""Bind typed plugin calls and validate capability scope."""

from __future__ import annotations

import asyncio
from functools import partial

from setup_system.configuration.process_settings import ProcessSettings
from setup_system.infrastructure.paths.app_directories import plugin_paths
from setup_system.infrastructure.processes.thread_bridge import ThreadBridge
from setup_system.infrastructure.secrets import read_secret
from setup_system.runtime.action_planning import plan_declared
from setup_system.runtime.configuration import Configuration
from setup_system.runtime.errors import ERROR_DECLARED_PERMISSION_REQUIRED, ERROR_NATIVE_STEP_SCOPE
from setup_system.runtime.registry import Registry
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.environment.native_files import NativeFiles
from setup_system.sdk.errors import SetupError
from setup_system.sdk.paths import AppPaths, UserPaths, require_user_paths
from setup_system.sdk.plugins import (
    Action,
    CapabilityHandler,
    Inputs,
    Plan,
    PluginContext,
    ProviderCalls,
    StepPlan,
    Values,
)
from setup_system.sdk.processes import ProcessRunner
from setup_system.sdk.system import CapabilityRequest, DownloadPort


class CallContexts:
    def __init__(
        self,
        paths: AppPaths,
        user: UserPaths | None,
        environment: EnvironmentService | None,
        runner: ProcessRunner,
        downloads: DownloadPort,
        process_settings: ProcessSettings,
        registry: Registry,
        configuration: Configuration,
        native_files: NativeFiles | None,
    ) -> None:
        self.paths = paths
        self.user = user
        self.environment = environment
        self.runner = runner
        self.downloads = downloads
        self.process_settings = process_settings
        self.registry = registry
        self.configuration = configuration
        self.native_files = native_files

    def providers(self, required: frozenset[str], enabled: set[str]) -> ProviderCalls:
        return ProviderCallsAdapter(self.registry, self, required, enabled)

    def context(
        self,
        plugin_id: str,
        providers: ProviderCalls,
        action: Action | None = None,
        *,
        settings: PluginSettings | None = None,
    ) -> PluginContext:
        return PluginContext(
            plugin_id=plugin_id,
            user=require_user_paths(self.user),
            paths=plugin_paths(self.paths, plugin_id),
            io=ThreadBridge(
                self.runner,
                self.environment,
                self.process_settings,
                timeout=None if settings is None else settings.timeout_seconds,
                downloads=self.downloads,
                native_files=self.native_files,
            ),
            providers=providers,
            action=action,
            secrets=partial(read_secret, plugin_id),
            settings=settings,
            settings_path=self.configuration.store.path,
        )

    async def for_provider(self, plugin_id: str, providers: ProviderCalls) -> PluginContext:
        settings = await asyncio.to_thread(
            self.configuration.resolve, self.registry.plugin(plugin_id)
        )
        return self.context(plugin_id, providers, settings=settings)


class ProviderCallsAdapter:
    def __init__(
        self,
        registry: Registry,
        contexts: CallContexts,
        required: frozenset[str],
        enabled: set[str],
    ) -> None:
        self.registry = registry
        self.contexts = contexts
        self.required = required
        self.enabled = enabled

    async def _provider(self, capability: str) -> tuple[str, CapabilityHandler, PluginContext]:
        if capability not in self.required:
            raise SetupError(ERROR_DECLARED_PERMISSION_REQUIRED, capability)
        plugin_id, provider = self.registry.provider(capability, self.enabled)
        return plugin_id, provider, await self.contexts.for_provider(plugin_id, self)

    async def inspect(self, request: CapabilityRequest) -> Values:
        _, provider, context = await self._provider(request.capability)
        return await provider.handler.inspect(request, context)

    async def plan(self, request: CapabilityRequest) -> StepPlan:
        plugin_id, provider, context = await self._provider(request.capability)
        step = await provider.handler.plan(request, context)
        if (
            step.plugin_id != plugin_id
            or step.capability != request.capability
            or not step.permissions <= provider.permissions
        ):
            raise SetupError(ERROR_NATIVE_STEP_SCOPE)
        return step

    async def plan_declared(self, action_id: str, inputs: Inputs, context: PluginContext) -> Plan:
        return await plan_declared(action_id, inputs, context)
