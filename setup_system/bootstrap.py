"""Compose the application and own its resources."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from setup_system.configuration import Settings
from setup_system.infrastructure.downloader import DownloadSettings, WheelDownloader
from setup_system.infrastructure.http import DownloadClient
from setup_system.infrastructure.packages import WheelInstaller
from setup_system.runtime import Registry, Runtime
from setup_system.sdk.application import ApplicationAPI
from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.paths import PathService
from setup_system.sdk.processes import AsyncProcessRunner


@asynccontextmanager
async def application() -> AsyncIterator[ApplicationAPI]:
    settings = Settings()
    path_service = PathService()
    snapshot = EnvironmentService.snapshot_current()
    user, paths = path_service.resolve_current(snapshot, settings=settings)
    environment = EnvironmentService(snapshot, user)
    runner = AsyncProcessRunner()
    registry = await asyncio.to_thread(Registry, settings.providers)
    async with httpx.AsyncClient(trust_env=False) as http:
        runtime = Runtime(
            settings=settings,
            paths=paths,
            user=user,
            environment=environment,
            runner=runner,
            downloads=DownloadClient(http),
            downloader=WheelDownloader(http, paths, DownloadSettings()),
            installer=WheelInstaller(paths.data_dir, settings.uv, runner, environment),
            path_service=path_service,
            registry=registry,
        )
        try:
            yield runtime
        finally:
            await runtime.close()


def launch_ui() -> None:
    from setup_system.ui import SetupApp

    async def run() -> None:
        async with application() as api:
            await SetupApp(api).run_async()

    asyncio.run(run())
