"""Resolve and validate action calls and prepare read-only previews."""

from __future__ import annotations

import asyncio
import hashlib

from setup_system.diagnostics import Redactor, present_error, secret_values
from setup_system.errors.catalog import (
    ERROR_INSPECTION_UNAVAILABLE,
    ERROR_PLUGIN_LOAD_FAILED,
)
from setup_system.runtime.action_planning import inspect_executable, prepare_action
from setup_system.runtime.call_context import CallContexts
from setup_system.runtime.catalog import Catalog
from setup_system.runtime.configuration import Configuration
from setup_system.runtime.errors import ERROR_ACTION_UNKNOWN, ERROR_PLUGIN_DISABLED
from setup_system.runtime.registry import InstalledPlugin, Registry
from setup_system.sdk.application import (
    ActionRequest,
    Preview,
)
from setup_system.sdk.configuration import ExecutableSettings, PluginSettings
from setup_system.sdk.errors import SetupError
from setup_system.sdk.errors.action import ActionError
from setup_system.sdk.errors.choices import UnknownChoiceProviderError
from setup_system.sdk.plugins import (
    Inputs,
    PluginContext,
    Result,
    Values,
)


def settings_digest(settings: PluginSettings) -> str:
    return hashlib.sha256(settings.model_dump_json().encode()).hexdigest()


class Review:
    def __init__(
        self,
        registry: Registry,
        plugin_configuration: Configuration,
        catalog: Catalog,
        contexts: CallContexts,
    ) -> None:
        self.registry = registry
        self.plugin_configuration = plugin_configuration
        self.catalog = catalog
        self.contexts = contexts
        environment = contexts.environment
        self.secrets = secret_values(environment.for_process()) if environment is not None else ()

    async def choices(
        self,
        plugin_id: str,
        provider: str,
        query: str,
        overrides: Values,
    ) -> list[str] | None:
        plugin = self.registry.plugin(plugin_id)
        settings = await asyncio.to_thread(self.plugin_configuration.resolve, plugin, overrides)
        definition = plugin.definition
        required = frozenset(
            requirement.id
            for action in (definition.registry.values() if definition is not None else ())
            for requirement in action.metadata.requires
        )
        context = self.contexts.context(
            plugin_id,
            self.contexts.providers(required, await self.catalog.enabled()),
            settings=settings,
        )
        choices = plugin.bind(context).choices
        if choices is None:
            raise UnknownChoiceProviderError(provider)
        return await choices(provider, query, settings, context)

    async def prepare(
        self,
        request: ActionRequest,
    ) -> tuple[InstalledPlugin, PluginSettings, Inputs, PluginContext, set[str]]:
        plugin = self.registry.plugin(request.plugin_id)
        config = await asyncio.to_thread(
            self.plugin_configuration.resolve, plugin, request.overrides
        )
        definition = plugin.definition
        if definition is None or not config.enabled:
            raise SetupError(ERROR_PLUGIN_DISABLED)
        try:
            handler = definition.registry[request.action_id]
        except KeyError as error:
            raise SetupError(ERROR_ACTION_UNKNOWN, request.action_id) from error
        enabled = await self.catalog.enabled()
        requirements = frozenset(r.id for r in handler.metadata.requires)
        for capability in requirements:
            self.registry.provider(capability, enabled)
        context = self.contexts.context(
            request.plugin_id,
            self.contexts.providers(requirements, enabled),
            handler.metadata,
            settings=config,
        )
        return plugin, config, handler.validate(request.inputs), context, enabled

    async def inspect(self, plugin_id: str) -> Result:
        plugin = self.registry.plugin(plugin_id)
        definition = plugin.definition
        if definition is None:
            raise SetupError(ERROR_PLUGIN_LOAD_FAILED, plugin.error)
        settings = await asyncio.to_thread(self.plugin_configuration.resolve, plugin)
        if not settings.enabled:
            raise SetupError(ERROR_PLUGIN_DISABLED)
        required = frozenset(
            requirement.id
            for action in definition.registry.values()
            for requirement in action.metadata.requires
        )
        enabled = await self.catalog.enabled()
        context = self.contexts.context(
            plugin_id,
            self.contexts.providers(required, enabled),
            settings=settings,
        )
        try:
            inspect = plugin.bind(context).inspect
            if inspect is not None:
                return await inspect(settings, context)
            if isinstance(settings, ExecutableSettings):
                return await inspect_executable(settings)
            raise SetupError(ERROR_INSPECTION_UNAVAILABLE)
        except Exception as error:
            raise ActionError(present_error(error, Redactor(self.secrets))) from None

    async def preview(self, request: ActionRequest) -> Preview:
        secrets = (*self.secrets, *secret_values(request.model_dump()))
        try:
            plugin, settings, inputs, context, _ = await self.prepare(request)
            action = plugin.bind(context).registry[request.action_id]
            plan = await prepare_action(action, settings, inputs, context)
            return Preview(request=request, plan=plan, settings_digest=settings_digest(settings))
        except Exception as error:
            raise ActionError(present_error(error, Redactor(secrets))) from None
