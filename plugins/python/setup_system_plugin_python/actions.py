"""Prepare Ruff and basedpyright from compatible hashed binary wheels."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

import anyio
from setup_system_toolchain.tools import Toolchain, execute

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import PluginContext
from setup_system_plugin_python.configuration.settings import Settings


class PluginActions(Toolchain):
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
                str(options.uv_executable),
                "--no-config",
                "--no-cache",
                "pip",
                "compile",
                "--no-build",
                "--python",
                str(options.executable),
                "--default-index",
                str(options.index_url),
                "--generate-hashes",
                "--output-file",
                str(output),
                str(specs),
            ],
            stage,
            context,
        )
        if output.stat().st_size > options.lock_max_bytes:
            raise ValueError("Tool release metadata exceeds the limit")
        return await anyio.to_thread.run_sync(output.read_bytes)

    def tool_binaries(self, settings: PluginSettings) -> dict[str, str]:
        return (
            self.binaries
            if Settings.model_validate(settings.model_dump()).type_checker
            else {"ruff": "bin/ruff"}
        )

    async def install_tools(
        self,
        stage: Path,
        folder: Path,
        lock: bytes,
        settings: PluginSettings,
        context: PluginContext,
    ) -> None:
        options = Settings.model_validate(settings.model_dump())
        requirements_file = stage / "requirements.txt"
        requirements_file.write_bytes(lock)
        await execute(
            [
                str(options.uv_executable),
                "--no-config",
                "--no-cache",
                "venv",
                "--relocatable",
                "--no-python-downloads",
                "--python",
                str(options.executable),
                str(folder),
            ],
            stage,
            context,
        )
        await execute(
            [
                str(options.uv_executable),
                "--no-config",
                "--no-cache",
                "pip",
                "install",
                "--no-build",
                "--require-hashes",
                "--default-index",
                str(options.index_url),
                "--python",
                str(folder / "bin/python"),
                "-r",
                str(requirements_file),
            ],
            stage,
            context,
        )
