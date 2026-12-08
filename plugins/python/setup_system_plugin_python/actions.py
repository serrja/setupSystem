"""Prepare Ruff and basedpyright from compatible hashed binary wheels."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import ClassVar

from setup_system_toolchain.tools import Toolchain, execute

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.paths import user_paths
from setup_system.sdk.plugins import PluginContext, run_sync
from setup_system_plugin_python.configuration.defaults import EXECUTABLE
from setup_system_plugin_python.configuration.settings import Settings


def uv() -> str:
    binary = shutil.which("uv") or next(
        (
            str(p)
            for p in (
                user_paths().home / ".local/bin/uv",
                Path("/usr/local/bin/uv"),
            )
            if p.is_file()
        ),
        None,
    )
    if not binary:
        raise ValueError("The uv package manager is unavailable")
    return str(Path(binary).absolute())


class PluginActions(Toolchain):
    executable = str(EXECUTABLE)

    binaries: ClassVar[dict[str, str]] = {
        "ruff": "bin/ruff",
        "basedpyright": "bin/basedpyright",
        "basedpyright-langserver": "bin/basedpyright-langserver",
    }

    async def lock(self, stage: Path, settings: PluginSettings, context: PluginContext) -> bytes:
        options = Settings.model_validate(settings.model_dump())
        specs = stage / "tools.in"
        specs.write_text("ruff\n" + ("basedpyright\n" if options.type_checker else ""))
        output = stage / "requirements.lock"
        await execute(
            [
                uv(),
                "--no-config",
                "--no-cache",
                "pip",
                "compile",
                "--no-build",
                "--python",
                sys.executable,
                "--default-index",
                "https://pypi.org/simple",
                "--generate-hashes",
                "--output-file",
                str(output),
                str(specs),
            ],
            stage,
            context,
        )
        if output.stat().st_size > 16 * 1024 * 1024:
            raise ValueError("Tool release metadata exceeds the limit")
        return await run_sync(output.read_bytes)

    def tool_binaries(self, settings: PluginSettings) -> dict[str, str]:
        return (
            self.binaries
            if Settings.model_validate(settings.model_dump()).type_checker
            else {"ruff": "bin/ruff"}
        )

    async def install_tools(
        self, stage: Path, folder: Path, lock: bytes, context: PluginContext
    ) -> None:
        requirements_file = stage / "requirements.txt"
        requirements_file.write_bytes(lock)
        await execute(
            [
                uv(),
                "--no-config",
                "--no-cache",
                "venv",
                "--relocatable",
                "--no-python-downloads",
                "--python",
                sys.executable,
                str(folder),
            ],
            stage,
            context,
        )
        await execute(
            [
                uv(),
                "--no-config",
                "--no-cache",
                "pip",
                "install",
                "--no-build",
                "--require-hashes",
                "--python",
                str(folder / "bin/python"),
                "-r",
                str(requirements_file),
            ],
            stage,
            context,
        )
