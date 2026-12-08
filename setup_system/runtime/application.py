"""Orchestrate the current configuration, preview and action."""

from __future__ import annotations

import asyncio
import hashlib
from importlib.resources import files
from uuid import UUID, uuid4

from pydantic import SecretStr

from setup_system.configuration import Settings
from setup_system.diagnostics import Redactor, present_error, secret_values
from setup_system.infrastructure.paths.app_directories import plugin_paths
from setup_system.infrastructure.processes.thread_bridge import ThreadBridge
from setup_system.infrastructure.settings import SettingsStore
from setup_system.runtime.access_service import AccessService
from setup_system.runtime.extension_connection import ExtensionConnection
from setup_system.runtime.registry import InstalledPlugin, Registry
from setup_system.sdk.access import (
    Interaction,
    NativeAction,
    Permission,
    store_secret,
)
from setup_system.sdk.application import (
    ActionRequest,
    Download,
    Operation,
    OperationStatus,
    PluginConfiguration,
    PluginInfo,
    Preview,
)
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.enums.setting_source import SettingSource
from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.errors.action import ActionError
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.paths import AppPaths, user_paths
from setup_system.sdk.plugins import (
    Action,
    ActionMode,
    CancellationPolicy,
    Inputs,
    Outcome,
    Plan,
    PluginContext,
    ProviderCalls,
    Result,
    StepPlan,
    StepReview,
    StorageScope,
    Values,
    form_schema,
)
from setup_system.sdk.processes import ProcessRunner
from setup_system.sdk.system import CapabilityRequest, DownloadPort


class _ProviderCalls:
    def __init__(
        self,
        runtime: Runtime,
        required: frozenset[str],
        enabled: set[str],
    ) -> None:
        self.runtime = runtime
        self.required = required
        self.enabled = enabled

    def _provider(self, capability: str) -> tuple[str, PluginContext]:
        if capability not in self.required:
            raise PermissionError(f"The action did not declare {capability}")
        plugin_id, _ = self.runtime.registry.provider(capability, self.enabled)
        return plugin_id, self.runtime.context(plugin_id, self)

    async def inspect(self, request: CapabilityRequest) -> Values:
        _, context = self._provider(request.capability)
        _, provider = self.runtime.registry.provider(request.capability, self.enabled)
        return await provider.handler.inspect(request, context)

    async def plan(self, request: CapabilityRequest) -> StepPlan:
        plugin_id, context = self._provider(request.capability)
        _, provider = self.runtime.registry.provider(request.capability, self.enabled)
        step = await provider.handler.plan(request, context)
        if (
            step.plugin_id != plugin_id
            or step.capability != request.capability
            or not step.permissions <= provider.permissions
        ):
            raise PermissionError("The provider returned an out-of-scope step")
        return step


def _digest(settings: PluginSettings) -> str:
    return hashlib.sha256(settings.model_dump_json().encode()).hexdigest()


def _validate_readback(plan: Plan, result: Result) -> Result:
    expected = {(row.kind, row.identity): row for row in plan.resources}
    observations = {(row.kind, row.identity): row for row in result.resources}
    if len(observations) != len(result.resources) or observations.keys() - expected.keys():
        raise ValueError("The action observed resources outside the reviewed plan")
    complete = result.outcome in {Outcome.COMPLETE, Outcome.CHANGED, Outcome.NO_CHANGES}
    if complete and (
        observations.keys() != expected.keys() or any(not row.verified for row in result.resources)
    ):
        return result.model_copy(
            update={
                "outcome": Outcome.PARTIAL,
                "message": result.message + "\nReadback did not verify every reviewed resource.",
            }
        )
    for key, row in observations.items():
        if row.verified:
            expected[key].validate_observation(row)
    return result


class Runtime:
    def __init__(
        self,
        *,
        settings: Settings,
        paths: AppPaths,
        environment: EnvironmentService | None,
        runner: ProcessRunner,
        downloads: DownloadPort,
        connection: ExtensionConnection,
        registry: Registry,
    ) -> None:
        self.settings = settings
        self.paths = paths
        self.environment = environment
        self.runner = runner
        self.downloads = downloads
        self.connection = connection
        self.registry = registry
        self.secrets = secret_values(environment.for_process()) if environment is not None else ()
        self._operation: Operation | None = None
        self._task: asyncio.Task[Result] | None = None

    def context(
        self,
        plugin_id: str,
        providers: ProviderCalls,
        action: Action | None = None,
        *,
        timeout: float = 30,
        confirmed: bool = False,
    ) -> PluginContext:
        return PluginContext(
            plugin_id=plugin_id,
            user=user_paths(),
            paths=plugin_paths(self.paths, plugin_id),
            io=ThreadBridge(
                self.runner,
                self.environment,
                timeout=timeout,
                downloads=self.downloads,
                terminal=bool(
                    confirmed and action and Permission.NATIVE_TERMINAL in action.permissions
                ),
            ),
            providers=providers,
            action=action,
        )

    def _store(self, plugin_id: str) -> SettingsStore:
        directory = plugin_paths(self.paths, plugin_id).config_dir
        return SettingsStore(directory / "settings.toml")

    def _resolve(
        self,
        plugin: InstalledPlugin,
        saved: Values,
        overrides: Values | None = None,
    ) -> tuple[PluginSettings, frozenset[str]]:
        definition = plugin.definition
        if definition is None:
            raise ValueError(plugin.error or "Extension is unavailable")
        definition.settings_model.model_validate(saved)
        return definition.settings_model.resolve(
            plugin.candidate.plugin_id,
            name=definition.name,
            saved=saved,
            dotenv=self.settings.plugin_dotenv,
            overrides=overrides,
        )

    def _configuration(self, plugin_id: str) -> PluginConfiguration:
        plugin = self.registry.plugin(plugin_id)
        definition = plugin.definition
        if definition is None:
            raise ValueError(plugin.error or "Extension is unavailable")
        fields = form_schema(definition.settings_model, StorageScope.SETTINGS)
        saved: Values = {}
        try:
            saved = self._store(plugin_id).load()
            config, environment = self._resolve(plugin, saved)
            return PluginConfiguration(
                schema_fields=fields,
                saved=saved,
                effective=config.model_dump(mode="json"),
                environment=environment,
                sources={
                    key: SettingSource.ENVIRONMENT
                    if key in environment
                    else SettingSource.SAVED
                    if key in saved
                    else SettingSource.DEFAULT
                    for key in type(config).model_fields
                },
            )
        except Exception as error:
            return PluginConfiguration(
                schema_fields=fields,
                saved=saved,
                effective={},
                environment=frozenset(),
                error=present_error(error, Redactor(secret_values(saved))),
            )

    async def configuration(self, plugin_id: str) -> PluginConfiguration:
        return await asyncio.to_thread(self._configuration, plugin_id)

    def _save(self, plugin_id: str, values: Values | None) -> PluginConfiguration:
        plugin = self.registry.plugin(plugin_id)
        saved = {} if values is None else values
        # An explicit reset remains available even if a separate environment source is invalid.
        if values is not None:
            self._resolve(plugin, saved)
        self._store(plugin_id).save(saved)
        return self._configuration(plugin_id)

    async def save(self, plugin_id: str, values: Values | None) -> PluginConfiguration:
        return await asyncio.to_thread(self._save, plugin_id, values)

    def _plugins(self) -> tuple[PluginInfo, ...] | None:
        result = []
        for plugin_id, plugin in self.registry.installed.items():
            definition = plugin.definition
            if definition is None:
                result.append(
                    PluginInfo(
                        plugin_id=plugin_id,
                        name=plugin_id,
                        version=plugin.candidate.version,
                        enabled=False,
                        load_error=plugin.error,
                    )
                )
                continue
            config = self._configuration(plugin_id)
            display = config.effective.get("name")
            result.append(
                PluginInfo(
                    plugin_id=plugin_id,
                    name=display if isinstance(display, str) and display else definition.name,
                    version=plugin.candidate.version,
                    enabled=config.effective.get("enabled") is True,
                    actions=tuple(item.metadata for item in definition.registry.values()) or None,
                    load_error=config.error.text if config.error is not None else None,
                )
            )
        return (
            tuple(sorted(result, key=lambda item: (item.name.casefold(), item.plugin_id)))
            if result
            else None
        )

    async def plugins(self) -> tuple[PluginInfo, ...] | None:
        return await asyncio.to_thread(self._plugins)

    async def _enabled(self) -> set[str]:
        rows = await self.plugins()
        return {row.plugin_id for row in rows if row.enabled} if rows is not None else set()

    async def help(self, plugin_id: str) -> str | None:
        plugin = self.registry.plugin(plugin_id)
        package = plugin.candidate.entry_point.split(":", 1)[0].split(".", 1)[0]

        def read() -> str | None:
            resource = files(package).joinpath("help.md")
            return resource.read_text(encoding="utf-8") if resource.is_file() else None

        return await asyncio.to_thread(read)

    async def schema(self, plugin_id: str, action_id: str) -> FieldSpec:
        plugin = self.registry.plugin(plugin_id)
        if plugin.definition is None:
            raise ValueError(plugin.error or "Extension is unavailable")
        return form_schema(plugin.definition.registry[action_id].schema, StorageScope.ACTION)

    async def set_secret(self, plugin_id: str, value: SecretStr) -> str:
        self.registry.plugin(plugin_id)
        try:
            return str(await store_secret(plugin_id, value))
        except Exception as error:
            raise RuntimeError(
                present_error(error, Redactor((value.get_secret_value(),))).text
            ) from None

    async def choices(
        self,
        plugin_id: str,
        provider: str,
        query: str,
        overrides: Values,
    ) -> list[str] | None:
        plugin = self.registry.plugin(plugin_id)
        saved = await asyncio.to_thread(self._store(plugin_id).load)
        settings, _ = await asyncio.to_thread(self._resolve, plugin, saved, overrides)
        definition = plugin.definition
        required = frozenset(
            requirement.id
            for action in (definition.registry.values() if definition is not None else ())
            for requirement in action.metadata.requires
        )
        context = self.context(
            plugin_id,
            _ProviderCalls(self, required, await self._enabled()),
            timeout=settings.timeout_seconds,
        )
        return await plugin.bind(context).services.choices(provider, query, settings, context)

    async def _prepare(
        self,
        request: ActionRequest,
        *,
        confirmed: bool = False,
    ) -> tuple[InstalledPlugin, PluginSettings, Inputs, PluginContext, set[str]]:
        plugin = self.registry.plugin(request.plugin_id)
        saved = await asyncio.to_thread(self._store(request.plugin_id).load)
        config, _ = await asyncio.to_thread(self._resolve, plugin, saved, request.overrides)
        definition = plugin.definition
        if definition is None or not config.enabled:
            raise ValueError("The selected extension is disabled or unavailable")
        try:
            handler = definition.registry[request.action_id]
        except KeyError as error:
            raise ValueError(f"Unknown action {request.action_id}") from error
        enabled = await self._enabled()
        requirements = frozenset(r.id for r in handler.metadata.requires)
        for capability in requirements:
            self.registry.provider(capability, enabled)
        context = self.context(
            request.plugin_id,
            _ProviderCalls(self, requirements, enabled),
            handler.metadata,
            timeout=config.timeout_seconds,
            confirmed=confirmed,
        )
        return plugin, config, handler.validate(request.inputs), context, enabled

    async def inspect(self, plugin_id: str) -> Result:
        plugin = self.registry.plugin(plugin_id)
        definition = plugin.definition
        if definition is None:
            raise ValueError(plugin.error or "Extension is unavailable")
        saved = await asyncio.to_thread(self._store(plugin_id).load)
        settings, _ = await asyncio.to_thread(self._resolve, plugin, saved)
        if not settings.enabled:
            raise PermissionError("Enable the extension before inspecting it")
        required = frozenset(
            requirement.id
            for action in definition.registry.values()
            for requirement in action.metadata.requires
        )
        enabled = await self._enabled()
        context = self.context(
            plugin_id,
            _ProviderCalls(self, required, enabled),
            timeout=settings.timeout_seconds,
        )
        try:
            return await plugin.bind(context).services.inspect(settings, context)
        except Exception as error:
            raise ActionError(present_error(error, Redactor(self.secrets))) from None

    async def preview(self, request: ActionRequest) -> Preview:
        secrets = (*self.secrets, *secret_values(request.model_dump()))
        try:
            plugin, settings, inputs, context, _ = await self._prepare(request)
            action = plugin.bind(context).registry[request.action_id]
            plan = await action.plan(settings, inputs, context)
            return Preview(request=request, plan=plan, settings_digest=_digest(settings))
        except Exception as error:
            raise ActionError(present_error(error, Redactor(secrets))) from None

    def start(self, preview: Preview, interaction: Interaction) -> Operation:
        if self._task is not None and not self._task.done():
            raise ValueError("Wait for the current action to finish")
        plugin = self.registry.plugin(preview.request.plugin_id)
        if plugin.definition is None:
            raise ValueError("The selected extension is unavailable")
        action = plugin.definition.registry[preview.request.action_id].metadata
        if action.mode in {ActionMode.MANUAL, ActionMode.READ_ONLY}:
            raise ValueError("This action completes during preview")
        if preview.plan.outcome is not Outcome.READY:
            raise ValueError(preview.plan.summary)
        can_cancel = bool(
            Permission.ROOT not in action.permissions
            and all(
                step.cancellation != CancellationPolicy.SAFE_BOUNDARY for step in preview.plan.steps
            )
            and Permission.NATIVE_TERMINAL in action.permissions
        )
        self._operation = Operation(
            id=uuid4(),
            plugin_id=preview.request.plugin_id,
            status=OperationStatus.RUNNING,
            can_cancel=can_cancel,
        )
        self._task = asyncio.create_task(self._execute(self._operation.id, preview, interaction))
        self._task.add_done_callback(self._finish)
        return self._operation

    async def _execute(
        self, operation_id: UUID, preview: Preview, interaction: Interaction
    ) -> Result:
        request = preview.request
        secrets = set((*self.secrets, *secret_values({**request.inputs, **request.overrides})))

        try:
            plugin, settings, inputs, context, enabled = await self._prepare(
                request, confirmed=True
            )
            secrets.update(secret_values(settings.model_dump()))
            bound = plugin.bind(context)
            action = bound.registry[request.action_id]
            fresh = await action.plan(settings, inputs, context)
            if fresh != preview.plan or _digest(settings) != preview.settings_digest:
                raise ValueError(
                    "Inputs, settings or current system facts changed. Review a new preview."
                )
            backend = (
                self.registry.authorization(enabled)
                if Permission.ROOT in action.metadata.permissions
                else None
            )
            access = AccessService(backend, user_paths())
            access.check(action.metadata.permissions, action.metadata.permissions)
            steps = fresh.steps
            if not steps and Permission.ROOT in action.metadata.permissions:
                steps = (
                    StepPlan(
                        step_key=action.metadata.step_key,
                        plugin_id=request.plugin_id,
                        handler=request.action_id,
                        permissions=frozenset(action.metadata.permissions),
                        cancellation=CancellationPolicy.SAFE_BOUNDARY,
                        resources=tuple(fresh.resources),
                        review=StepReview.from_plan(fresh),
                        payload={
                            "settings": settings.model_dump(mode="json"),
                            "inputs": inputs.model_dump(mode="json"),
                        },
                    ),
                )
            if steps:
                for step in steps:
                    if step.capability is None and (
                        step.plugin_id != request.plugin_id or step.handler != request.action_id
                    ):
                        raise PermissionError("The reviewed action does not own its native step")
                    access.check(action.metadata.permissions, step.permissions)
                    if step.capability is not None:
                        owner, provider = self.registry.provider(step.capability, enabled)
                        if owner != step.plugin_id or not step.permissions <= provider.permissions:
                            raise PermissionError("Provider selection changed since preview")
                    if Permission.ROOT not in step.permissions:
                        raise ValueError("Native steps require a system authorization grant")
                    result = await access.execute(
                        NativeAction(
                            operation_id=operation_id,
                            plugin_id=request.plugin_id,
                            action_id=request.action_id,
                            user=user_paths(),
                            step=step,
                        ),
                        interaction,
                    )
                    if result.outcome not in {
                        Outcome.COMPLETE,
                        Outcome.CHANGED,
                        Outcome.NO_CHANGES,
                    }:
                        return result
                if len(steps) == 1 and steps[0].capability is not None:
                    _, cap = self.registry.provider(steps[0].capability, enabled)
                    return await cap.handler.readback(
                        steps[0], self.context(steps[0].plugin_id, context.providers)
                    )
            else:
                if action.executor is None:
                    raise ValueError("The action has no execution handler")
                result = await action.executor(request.action_id, settings, inputs, fresh, context)
                if result.outcome not in {
                    Outcome.COMPLETE,
                    Outcome.CHANGED,
                    Outcome.NO_CHANGES,
                    Outcome.NEEDS_REBOOT,
                }:
                    return result
            observed = await action.observe(fresh, settings, inputs, context)
            return _validate_readback(fresh, observed)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            raise ActionError(present_error(error, Redactor(secrets))) from None

    def _finish(self, task: asyncio.Task[Result]) -> None:
        if not task.cancelled():
            task.exception()
        if self._task is task and self._operation is not None:
            self._operation = self._operation.model_copy(
                update={
                    "status": OperationStatus.COMPLETE,
                    "can_cancel": False,
                }
            )

    def active_operation(self) -> Operation | None:
        return self._operation

    async def result(self, operation_id: UUID) -> Result:
        task = self._task
        if task is None or self._operation is None or self._operation.id != operation_id:
            raise ValueError("The requested action is no longer current")
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.cancelled():
                return Result(
                    outcome=Outcome.CANCELLED, message="Cancelled. Check for partial changes."
                )
            raise

    def cancel(self, operation_id: UUID) -> bool:
        return bool(
            self._operation is not None
            and self._operation.id == operation_id
            and self._operation.can_cancel
            and self._task is not None
            and self._task.cancel()
        )

    async def download(self, source: str, sha256: str | None) -> Download:
        return await self.connection.download(source, sha256)

    async def connect(self, download_id: UUID) -> None:
        await self.connection.connect(download_id)

    async def close(self) -> None:
        if self._task is not None and self._operation is not None:
            self.cancel(self._operation.id)
            await asyncio.gather(self._task, return_exceptions=True)
        await self.connection.close()
