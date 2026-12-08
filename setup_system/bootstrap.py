"""Compose the application and own its resources."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import anyio
import httpx
from pydantic import ValidationError
from pydantic_settings import SettingsError

from setup_system.configuration import Settings
from setup_system.configuration.download_settings import DownloadSettings
from setup_system.configuration.package_settings import PackageSettings
from setup_system.configuration.process_settings import ProcessSettings
from setup_system.errors.catalog import ERROR_HOST_CONFIGURATION_INVALID, ERROR_UI_FAILED
from setup_system.infrastructure.discovery import discover_plugins
from setup_system.infrastructure.downloading.artifact_writer import ArtifactWriter
from setup_system.infrastructure.downloading.http_transport import HttpTransport
from setup_system.infrastructure.downloading.origin_policy import OriginPolicy
from setup_system.infrastructure.downloading.retry_policy import RetryPolicy
from setup_system.infrastructure.downloading.wheel_downloader import WheelDownloader
from setup_system.infrastructure.http import DownloadClient
from setup_system.infrastructure.packages import WheelInstaller
from setup_system.infrastructure.paths.app_directories import app_paths
from setup_system.infrastructure.processes.async_process_runner import AsyncProcessRunner
from setup_system.infrastructure.processes.thread_bridge import ThreadBridge
from setup_system.runtime import Registry, Runtime
from setup_system.runtime.extension_connection import ExtensionConnection
from setup_system.runtime.provider_selection import ProviderSelection
from setup_system.sdk.application import ApplicationAPI
from setup_system.sdk.errors import SetupError
from setup_system.sdk.paths import using_paths
from setup_system.sdk.processes import NativeProcess, ThreadIO
from setup_system.sdk.system.download import DownloadPort


def _registry(settings: Settings) -> Registry:
    return Registry(ProviderSelection(settings.providers), discover_plugins())


@asynccontextmanager
async def application(settings: Settings | None = None) -> AsyncIterator[ApplicationAPI]:
    options = settings if settings is not None else Settings()
    registry = await asyncio.to_thread(_registry, options)
    platform_factory = registry.platform()
    platform = await asyncio.to_thread(platform_factory) if platform_factory is not None else None
    user = platform.user if platform is not None else None
    paths = app_paths(options, user)
    runner = AsyncProcessRunner(ProcessSettings())
    transfer = DownloadSettings()
    async with httpx.AsyncClient(trust_env=False) as http:
        runtime = Runtime(
            settings=options,
            paths=paths,
            environment=platform.environment if platform is not None else None,
            runner=runner,
            downloads=DownloadClient(http),
            connection=ExtensionConnection(
                WheelDownloader(
                    HttpTransport(http, OriginPolicy(transfer.allowed_origins), transfer),
                    ArtifactWriter(paths.cache_dir / "downloads", transfer.maximum_bytes),
                    RetryPolicy(transfer),
                ),
                WheelInstaller(
                    paths.data_dir,
                    PackageSettings(),
                    runner,
                    platform.package_environment if platform is not None else {},
                ),
            ),
            registry=registry,
        )
        with using_paths(user, paths):
            try:
                yield runtime
            finally:
                await runtime.close()


async def run_native[T](
    function: Callable[[ThreadIO], T],
    native: NativeProcess | None = None,
    downloads: DownloadPort | None = None,
) -> T:
    """Supply the process adapter to a package-owned standalone entry point."""
    return await anyio.to_thread.run_sync(
        function,
        ThreadBridge(
            AsyncProcessRunner(ProcessSettings()),
            None,
            downloads=downloads,
            native=native,
        ),
    )


def launch_ui() -> None:
    from setup_system.ui import SetupApp

    async def run() -> None:
        try:
            settings = Settings()
        except (ValidationError, SettingsError) as error:
            raise SetupError(ERROR_HOST_CONFIGURATION_INVALID) from error
        async with application(settings) as api:
            ui = SetupApp(api, clear_on_exit=settings.ui_clear_on_exit)
            await ui.run_async()
            if ui.return_code:
                raise SetupError(ERROR_UI_FAILED)

    asyncio.run(run())
