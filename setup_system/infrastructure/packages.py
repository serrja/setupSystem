"""Connect a reviewed wheel to the explicitly selected application environment."""

from __future__ import annotations

import asyncio
import sys
import tempfile
from configparser import ConfigParser
from email.parser import BytesParser
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZipFile

from filelock import FileLock, Timeout
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import Version

from setup_system.infrastructure.discovery import discover_plugins
from setup_system.sdk import PLUGIN_GROUP
from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.processes import AsyncProcessRunner, ProcessRequest
from setup_system.sdk.settings import validate_prefixes


class WheelInstaller:
    def __init__(
        self,
        root: Path,
        uv: Path | None,
        runner: AsyncProcessRunner,
        environment: EnvironmentService,
    ) -> None:
        self.root = root / "python"
        self.uv = uv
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
            raise ValueError(
                f"Run setup-system from its managed environment at {self.root}. "
                "See the plugin connection instructions to provision it."
            )
        return executable

    async def connect(self, wheel: Path) -> None:
        interpreter = self.interpreter()
        if self.uv is None:
            raise ValueError("Set SETUP_SYSTEM_UV to the absolute path of uv 0.12.15")
        lock = FileLock(self.root / ".setup-system-package.lock")
        try:
            lock.acquire(timeout=0)
        except Timeout as error:
            raise RuntimeError(
                "The application environment already has a package operation"
            ) from error
        try:
            await self._install(interpreter, wheel)
        finally:
            lock.release()

    async def _install(self, interpreter: Path, wheel: Path) -> None:
        snapshot = self.environment.for_process()
        env = {
            key: value
            for key, value in snapshot.items()
            if key.upper()
            in {
                "PATH",
                "HOME",
                "USERPROFILE",
                "SYSTEMROOT",
                "WINDIR",
                "TMP",
                "TEMP",
                "TMPDIR",
                "LANG",
                "LC_ALL",
            }
        }
        uv = str(self.uv)
        version = await self.runner.run(
            ProcessRequest(
                argv=(uv, "--no-config", "--version"),
                env=env,
                check=True,
                timeout_seconds=10,
            )
        )
        if version.stdout is None or version.stdout.split()[:2] != [b"uv", b"0.12.15"]:
            raise ValueError("Connecting extensions requires uv 0.12.15")

        name = await asyncio.to_thread(self._plugin_wheel, wheel)
        installed = await asyncio.to_thread(self._installed)
        if name in installed:
            raise ValueError(
                f"{name} is already installed. Use a fresh managed environment to upgrade."
            )
        with tempfile.TemporaryDirectory(prefix="setup-system-constraints-") as directory:
            constraints = Path(directory) / "installed.txt"
            constraints.write_text(
                "".join(f"{key}=={value}\n" for key, value in sorted(installed.items())),
                encoding="utf-8",
            )
            base = (
                uv,
                "pip",
                "install",
                "--no-config",
                "--no-python-downloads",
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
                    timeout_seconds=180,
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

    @staticmethod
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

    @staticmethod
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
