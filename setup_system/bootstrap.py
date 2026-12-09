"""Compose the application and own its resources."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from pydantic_settings import BaseSettings

from setup_system.configuration import Settings
from setup_system.configuration.download_settings import DownloadSettings
from setup_system.configuration.package_settings import PackageSettings
from setup_system.configuration.process_settings import ProcessSettings
from setup_system.diagnostics import Redactor, present_error
from setup_system.errors.catalog import ERROR_CONFIGURATION_VALUE_INVALID, ERROR_UI_FAILED
from setup_system.infrastructure.discovery import discover_plugins, load_factory
from setup_system.infrastructure.discovery.native_loader import native_mechanics
from setup_system.infrastructure.downloading.artifact_writer import ArtifactWriter
from setup_system.infrastructure.downloading.http_transport import HttpTransport
from setup_system.infrastructure.downloading.origin_policy import OriginPolicy
from setup_system.infrastructure.downloading.retry_policy import RetryPolicy
from setup_system.infrastructure.downloading.wheel_downloader import WheelDownloader
from setup_system.infrastructure.http import DownloadClient
from setup_system.infrastructure.packages import WheelInstaller
from setup_system.infrastructure.paths.app_directories import app_paths
from setup_system.infrastructure.processes.async_process_runner import AsyncProcessRunner
from setup_system.infrastructure.settings import SettingsStore, dotenv_fields, effective_settings
from setup_system.runtime import Registry, Runtime
from setup_system.runtime.call_context import CallContexts
from setup_system.runtime.catalog import Catalog
from setup_system.runtime.configuration import Configuration
from setup_system.runtime.execution import Execution
from setup_system.runtime.extension_connection import ExtensionConnection
from setup_system.runtime.operations import Operations
from setup_system.runtime.provider_selection import ProviderSelection
from setup_system.runtime.registry import InstalledPlugin
from setup_system.runtime.review import Review
from setup_system.sdk.application import ApplicationAPI
from setup_system.sdk.errors import SetupError
from setup_system.sdk.paths import using_paths


def _registry(settings: Settings) -> Registry:
    registrations = []
    for candidate in discover_plugins() or ():
        try:
            factory, definition = load_factory(candidate)
        except Exception as error:
            registrations.append(
                InstalledPlugin(candidate, error=present_error(error, Redactor()).text)
            )
        else:
            registrations.append(InstalledPlugin(candidate, factory, definition))
    return Registry(ProviderSelection(settings.providers), registrations)


def _dotenv_path(selection: Path | None) -> Path | None:
    if selection is not None:
        return selection.absolute()
    value = os.environ.get("SETUP_SYSTEM_ENV_FILE")
    if value is None:
        return None
    path = Path(value)
    if not path.is_absolute():
        raise SetupError(
            ERROR_CONFIGURATION_VALUE_INVALID, "SETUP_SYSTEM_ENV_FILE must be absolute"
        )
    return path


def _settings[T: BaseSettings](model: type[T], document: dict[str, str]) -> T:
    excluded = (
        (
            "SETUP_SYSTEM_ENV_FILE",
            "SETUP_SYSTEM_PLUGIN_",
            "SETUP_SYSTEM_PROCESS_",
            "SETUP_SYSTEM_DOWNLOAD_",
            "SETUP_SYSTEM_PACKAGE_",
        )
        if model is Settings
        else ()
    )
    values = dotenv_fields(model, document, excluded)
    return effective_settings(model, values, excluded=excluded)[0]


@asynccontextmanager
async def application(
    settings: Settings,
    store: SettingsStore,
    document: dict[str, str],
) -> AsyncIterator[ApplicationAPI]:
    options = settings
    registry = await asyncio.to_thread(_registry, options)
    configuration = Configuration(store, registry)
    catalog = Catalog(registry, configuration)
    enabled = await catalog.enabled()
    platform_factory = registry.platform(enabled)
    native = await asyncio.to_thread(native_mechanics, registry.selection, enabled)
    platform = await asyncio.to_thread(platform_factory) if platform_factory is not None else None
    user = platform.user if platform is not None else None
    paths = app_paths(options, user)
    process = _settings(ProcessSettings, document)
    runner = AsyncProcessRunner(process)
    transfer = _settings(DownloadSettings, document)
    packages = _settings(PackageSettings, document)
    async with httpx.AsyncClient(trust_env=False) as http:
        contexts = CallContexts(
            paths,
            user,
            platform.environment if platform is not None else None,
            runner,
            DownloadClient(http, transfer),
            process,
            registry,
            configuration,
            native.files if native is not None else None,
        )
        review = Review(registry, configuration, catalog, contexts)
        execution = Execution(registry, review, contexts)
        operations = Operations(registry, execution)
        connection = ExtensionConnection(
            WheelDownloader(
                HttpTransport(http, OriginPolicy(transfer.allowed_origins), transfer),
                ArtifactWriter(paths.cache_dir / "downloads", transfer.maximum_bytes),
                RetryPolicy(transfer),
            ),
            WheelInstaller(
                paths.data_dir,
                packages,
                runner,
                platform.package_environment if platform is not None else {},
            ),
        )
        runtime = Runtime(configuration, catalog, review, operations, connection)
        with using_paths(user, paths):
            try:
                yield runtime
            finally:
                await runtime.close()


def launch_ui(*, env_file: Path | None = None) -> None:
    from setup_system.ui import SetupApp
    from setup_system.ui.choice_results import ChoicePolicy
    from setup_system.ui.terminal import Terminal

    async def run() -> None:
        store = SettingsStore(_dotenv_path(env_file))
        document, _ = await asyncio.to_thread(store.load)
        settings = _settings(Settings, document)
        async with application(settings, store, document) as api:
            ui = SetupApp(
                api,
                choices=ChoicePolicy(
                    settings.ui_choice_page_size, settings.ui_choice_debounce_seconds
                ),
            )
            terminal = Terminal()
            interface = asyncio.create_task(ui.run_async())
            try:
                # Textual consumes cancellation in its message loop. Keep it
                # on its own task so asyncio.Runner can report a real SIGINT.
                await asyncio.shield(interface)
            except asyncio.CancelledError:
                ui.close_interface()
                while not interface.done():
                    try:
                        await asyncio.shield(interface)
                    except asyncio.CancelledError:
                        continue
                    except Exception:
                        break
                if not interface.cancelled():
                    interface.exception()
                raise
            finally:
                if settings.ui_clear_on_exit:
                    terminal.clear()
            if ui.return_code:
                raise SetupError(ERROR_UI_FAILED)

    asyncio.run(run())
