"""Host composition for standalone native modules and build tools."""

from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
import httpx
from pydantic_settings import BaseSettings

from setup_system.configuration.download_settings import DownloadSettings
from setup_system.configuration.process_settings import ProcessSettings
from setup_system.diagnostics import Redactor, present_error, secret_values
from setup_system.infrastructure.discovery.native_loader import native_mechanics
from setup_system.infrastructure.http import DownloadClient as DownloadClient
from setup_system.infrastructure.processes.async_process_runner import AsyncProcessRunner
from setup_system.infrastructure.processes.thread_bridge import ThreadBridge
from setup_system.infrastructure.settings import SettingsStore, dotenv_fields, effective_settings
from setup_system.runtime.provider_selection import ProviderSelection
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system.download import DownloadPort


def _document(selection: Path | None = None) -> dict[str, str]:
    selected = os.environ.get("SETUP_SYSTEM_ENV_FILE")
    path = selection if selection is not None else (None if selected is None else Path(selected))
    if path is not None and not path.is_absolute():
        from setup_system.errors.catalog import ERROR_CONFIGURATION_VALUE_INVALID
        from setup_system.sdk.errors import SetupError

        raise SetupError(
            ERROR_CONFIGURATION_VALUE_INVALID, "SETUP_SYSTEM_ENV_FILE must be absolute"
        )
    return SettingsStore(path).load()[0]


def load_settings[T: BaseSettings](model: type[T], selection: Path | None = None) -> T:
    document = _document(selection)
    return effective_settings(model, dotenv_fields(model, document))[0]


async def run_native[T](
    function: Callable[[ThreadIO], T],
    interactive: bool = False,
    downloads: DownloadPort | None = None,
    settings_path: Path | None = None,
) -> T:
    process = await anyio.to_thread.run_sync(load_settings, ProcessSettings, settings_path)
    native = await anyio.to_thread.run_sync(native_mechanics, ProviderSelection({}))
    return await anyio.to_thread.run_sync(
        function,
        ThreadBridge(
            AsyncProcessRunner(process),
            None,
            process,
            downloads=downloads,
            native=native.process if native is not None and interactive else None,
            native_files=native.files if native is not None else None,
        ),
    )


@asynccontextmanager
async def download_session() -> AsyncIterator[DownloadClient]:
    settings = await anyio.to_thread.run_sync(load_settings, DownloadSettings)
    async with httpx.AsyncClient(trust_env=False) as http:
        yield DownloadClient(http, settings)


def report_failure(error: Exception, inputs: object = None) -> ErrorReport:
    return present_error(error, Redactor(secret_values(inputs)))


def native_main(function: Callable[[ThreadIO], None]) -> None:
    """Run an installed helper and report failure after its worker closes."""
    try:
        anyio.run(run_native, function)
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except Exception as error:
        print(report_failure(error).text, file=sys.stderr)
        raise SystemExit(1) from None
