"""Connect a reviewed wheel to the explicitly selected application environment."""

from __future__ import annotations

import asyncio
import sys
from configparser import ConfigParser
from email.parser import BytesParser
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZipFile

import aiofiles
import aiofiles.tempfile
from filelock import AsyncFileLock, Timeout
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import InvalidVersion, Version

from setup_system.configuration.package_settings import PackageSettings
from setup_system.errors.catalog import (
    ERROR_PACKAGE_ENVIRONMENT_UNMANAGED,
    ERROR_PACKAGE_TOOL_UNCONFIGURED,
    ERROR_PACKAGE_TOOL_VERSION_UNSUPPORTED,
)
from setup_system.infrastructure.discovery import discover_plugins
from setup_system.sdk import PLUGIN_GROUP
from setup_system.sdk.configuration import validate_prefixes
from setup_system.sdk.errors import SetupError
from setup_system.sdk.processes import ProcessRequest, ProcessRunner


class WheelInstaller:
    def __init__(
        self,
        root: Path,
        settings: PackageSettings,
        runner: ProcessRunner,
        environment: dict[str, str],
    ) -> None:
        self.root = root / "python"
        self.settings = settings
        self.runner = runner
        self.environment = environment

    def interpreter(self) -> Path:
        prefix = Path(sys.prefix).resolve()
        executable = Path(sys.executable)
        if (
            prefix != self.root.resolve()
            or sys.prefix == sys.base_prefix
            or executable.parent.parent.resolve() != prefix
            or not (prefix / ".setup-system-managed").is_file()
            or not (prefix / "pyvenv.cfg").is_file()
        ):
            raise SetupError(
                ERROR_PACKAGE_ENVIRONMENT_UNMANAGED,
                f"Start setup-system from a marked application environment at {self.root}.",
            )
        return executable

    async def connect(self, wheel: Path) -> None:
        interpreter = await asyncio.to_thread(self.interpreter)
        if self.settings.uv_executable is None:
            raise SetupError(ERROR_PACKAGE_TOOL_UNCONFIGURED)
        lock = AsyncFileLock(self.root / ".setup-system-package.lock", timeout=0)
        try:
            async with lock:
                await self._install(interpreter, wheel)
        except Timeout as error:
            raise RuntimeError(
                "The application environment already has a package operation"
            ) from error

    async def _install(self, interpreter: Path, wheel: Path) -> None:
        env = self.environment
        uv = str(self.settings.uv_executable)
        version = await self.runner.run(
            ProcessRequest(
                argv=(uv, "--no-config", "--version"),
                env=env,
                check=True,
                timeout_seconds=self.settings.uv_version_timeout,
            )
        )
        try:
            executable, reported, *_ = (version.stdout or b"").decode("ascii").split()
            supported = executable == "uv" and Version(reported) in SpecifierSet(
                self.settings.uv_version_specifier
            )
        except (ValueError, InvalidVersion, UnicodeError) as error:
            raise SetupError(ERROR_PACKAGE_TOOL_VERSION_UNSUPPORTED) from error
        if not supported:
            raise SetupError(ERROR_PACKAGE_TOOL_VERSION_UNSUPPORTED)

        name = await asyncio.to_thread(_plugin_wheel, wheel)
        installed = await asyncio.to_thread(_installed)
        if name in installed:
            raise ValueError(
                f"{name} is already installed. Use a fresh managed environment to upgrade."
            )
        async with aiofiles.tempfile.TemporaryDirectory(
            prefix="setup-system-constraints-", dir=self.root
        ) as directory:
            constraints = Path(directory) / "installed.txt"
            async with aiofiles.open(constraints, "w", encoding="utf-8") as stream:
                await stream.write(
                    "".join(f"{key}=={value}\n" for key, value in sorted(installed.items()))
                )
            base = (
                uv,
                "pip",
                "install",
                "--no-config",
                "--no-python-downloads",
                "--cache-dir",
                str(self.root / ".setup-system-uv-cache"),
                "--python",
                str(interpreter),
                "--only-binary=:all:",
                "--strict",
                "--constraint",
                str(constraints),
                str(wheel),
            )
            await self.runner.run(
                ProcessRequest(
                    argv=(*base, "--dry-run"),
                    env=env,
                    timeout_seconds=self.settings.preflight_timeout,
                    check=True,
                )
            )
            # Cancellation after mutation begins waits for uv to report its actual outcome.
            installation = asyncio.create_task(
                self.runner.run(
                    ProcessRequest(
                        argv=base,
                        env=env,
                        check=True,
                    )
                )
            )
            try:
                await asyncio.shield(installation)
            except asyncio.CancelledError:
                while not installation.done():
                    try:
                        await asyncio.shield(installation)
                    except asyncio.CancelledError:
                        continue
                installation.result()
                raise


def _plugin_wheel(wheel: Path) -> str:
    name, version, _, _ = parse_wheel_filename(wheel.name)
    with ZipFile(wheel) as archive:
        root = f"{name.replace('-', '_')}-{version}.dist-info"
        data = {}
        for filename in ("METADATA", "entry_points.txt"):
            member = archive.getinfo(f"{root}/{filename}")
            if member.file_size > 256 * 1024:
                raise ValueError("Extension metadata exceeds its size limit")
            data[filename] = archive.read(member)
    metadata = BytesParser().parsebytes(data["METADATA"])
    if canonicalize_name(metadata["Name"]) != name or Version(metadata["Version"]) != version:
        raise ValueError("Extension metadata does not match the wheel filename")
    points = ConfigParser(interpolation=None)
    points.read_string(data["entry_points.txt"].decode("utf-8"))
    if not points.has_section(PLUGIN_GROUP) or not points[PLUGIN_GROUP]:
        raise ValueError("The reviewed wheel does not advertise an extension")
    existing = discover_plugins()
    validate_prefixes(
        (
            *(() if existing is None else (item.plugin_id for item in existing)),
            *points[PLUGIN_GROUP],
        )
    )
    return name


def _installed() -> dict[str, str]:
    result: dict[str, str] = {}
    for dist in distributions():
        name = canonicalize_name(dist.metadata["Name"])
        if name in result:
            raise ValueError(f"Multiple distributions provide {name}")
        result[name] = dist.version
    if "setup-system" not in result:
        raise ValueError("The managed interpreter has no installed host distribution")
    return result
