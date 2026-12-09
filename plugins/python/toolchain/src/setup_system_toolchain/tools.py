"""Install and inspect the Python plugin's current private tool environment."""

from __future__ import annotations

import hashlib
import os
import shlex
import tempfile
from functools import partial
from pathlib import Path
from typing import ClassVar

import anyio
from setup_system_plugin_linux.files.cleanup import file_removal, remove_file
from setup_system_plugin_linux.files.file_publication import observe
from setup_system_plugin_linux.files.managed_files import apply_files
from setup_system_plugin_linux.files.recorded_tree import record_tree, remove_recorded
from setup_system_plugin_linux.files.user_storage import (
    checked_directory,
    inside_home,
    private_directory,
)
from setup_system_plugin_linux.posix.atomic_rename import exchange, rename_new

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import (
    FileResourceKind,
    Inputs,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceEffect,
    ResourceOwnership,
    Result,
)
from setup_system.sdk.processes import ProcessRequest
from setup_system_toolchain.enums.tool_action import ToolAction as ToolAction


async def execute(argv: list[str], stage: Path, context: PluginContext) -> None:
    await context.io.runner.run(
        ProcessRequest(
            argv=tuple(argv),
            cwd=stage,
            check=True,
            timeout_seconds=context.io.timeout,
            env={
                "HOME": str(stage),
                "TMPDIR": str(stage),
                "PATH": "/usr/bin:/bin",
                "LANG": "C.UTF-8",
                "UV_NO_CONFIG": "1",
                "UV_NO_PROGRESS": "1",
            },
        )
    )


def destination(context: PluginContext) -> Path:
    return inside_home(context.paths.data_dir / "tools")


def contents(folder: Path) -> str:
    checked_directory(folder)
    records = record_tree(folder)
    digest = hashlib.sha256()
    for relative, (_, _, mode, content) in sorted(records.items()):
        if relative != ".setup-system-tools":
            digest.update(os.fsencode(relative) + b"\0" + str(mode).encode() + b"\0")
            digest.update(os.fsencode(content) + b"\0")
    return digest.hexdigest()


class Toolchain:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    binaries: ClassVar[dict[str, str]]

    async def lock(self, stage: Path, settings: PluginSettings, context: PluginContext) -> bytes:
        raise NotImplementedError

    async def install_tools(
        self,
        stage: Path,
        folder: Path,
        lock: bytes,
        settings: PluginSettings,
        context: PluginContext,
    ) -> None:
        raise NotImplementedError

    def tool_binaries(self, settings: PluginSettings) -> dict[str, str]:
        return self.binaries

    def installed(self, folder: Path) -> tuple[str, str] | None:
        if not os.path.lexists(folder):
            return None
        checked_directory(folder)
        marker = folder / ".setup-system-tools"
        state = observe(marker)
        if state is None or marker.stat().st_size != 130:
            raise ValueError("The tools directory has no valid installation marker")
        lock_digest, tree_digest = marker.read_text(encoding="ascii").splitlines()
        if contents(folder) != tree_digest:
            raise ValueError("The private tool environment has local changes")
        return lock_digest, tree_digest

    def wrappers(self, context: PluginContext, settings: PluginSettings) -> dict[Path, bytes]:
        root = destination(context)
        return {
            inside_home(context.user.home / ".local/bin" / name): (
                "#!/bin/sh\nexport PYTHONDONTWRITEBYTECODE=1\n"
                f'exec {shlex.quote(str(root / binary))} "$@"\n'
            ).encode()
            for name, binary in self.tool_binaries(settings).items()
        }

    def _plan(self, lock: bytes, settings: PluginSettings, context: PluginContext) -> Plan:
        folder = destination(context)
        checked_directory(folder.parent)
        current = self.installed(folder)
        digest = hashlib.sha256(lock).hexdigest()
        changed = current is None or current[0] != digest
        resources = [
            Resource(
                kind=FileResourceKind.DIRECTORY,
                identity=str(folder),
                before=None if current is None else current[0],
                after=digest,
                ownership=ResourceOwnership.CREATED
                if current is None
                else ResourceOwnership.MODIFIED,
            )
        ]
        for path, content in self.wrappers(context, settings).items():
            old = observe(path)
            after = hashlib.sha256(content).hexdigest()
            if old and (old.sha256 != after or old.mode != 0o755):
                raise ValueError(f"A different command already exists at {path}")
            changed |= old is None
            resources.append(
                Resource(
                    kind=FileResourceKind.FILE,
                    identity=str(path),
                    ownership=ResourceOwnership.CREATED,
                    before=None if old is None else old.sha256,
                    after=after,
                    permissions=0o755,
                )
            )
        return Plan(
            summary="Publish Ruff and the selected Python editor tools",
            warnings=["Close any editor tools using the environment before continuing."],
            outcome=Outcome.READY if changed else Outcome.NO_CHANGES,
            resources=resources,
        )

    def _context(self, context: PluginContext | None) -> PluginContext:
        resolved = self.context if context is None else context
        if resolved is None:
            raise ValueError("The Python tools require an extension context")
        return resolved

    async def plan_status(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        resolved = self._context(context)
        folder = destination(resolved)
        installed = await anyio.to_thread.run_sync(self.installed, folder)
        available = installed is not None and all(
            os.access(folder / binary, os.X_OK) for binary in self.tool_binaries(settings).values()
        )
        return Plan(
            summary="The selected editor tools are available"
            if available
            else "Configure the selected editor tools",
            outcome=Outcome.NO_CHANGES if available else Outcome.NEEDS_USER_ACTION,
        )

    async def plan_tools(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        resolved = self._context(context)
        with tempfile.TemporaryDirectory() as stage:
            lock = await self.lock(Path(stage), settings, resolved)
        return await anyio.to_thread.run_sync(self._plan, lock, settings, resolved)

    async def build_tools(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
        context: PluginContext,
    ) -> Result:
        folder = destination(context)
        digest_row = plan.resource(FileResourceKind.DIRECTORY)
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            lock = await self.lock(stage, settings, context)
            if await anyio.to_thread.run_sync(self._plan, lock, settings, context) != plan:
                raise ValueError("The resolved tools or command paths changed")
            if digest_row.before != digest_row.after:
                with private_directory(folder.parent):
                    pass
                with tempfile.TemporaryDirectory(prefix=".tools-", dir=folder.parent) as staged:
                    candidate = Path(staged) / "environment"
                    await self.install_tools(stage, candidate, lock, settings, context)
                    if not all(
                        os.access(candidate / binary, os.X_OK)
                        for binary in self.tool_binaries(settings).values()
                    ):
                        raise ValueError("Expected executable tools are missing")
                    tree = await anyio.to_thread.run_sync(contents, candidate)
                    (candidate / ".setup-system-tools").write_text(
                        f"{digest_row.after}\n{tree}\n", encoding="ascii"
                    )
                    await anyio.to_thread.run_sync(
                        self._publish, candidate, folder, digest_row.before
                    )
            desired = self.wrappers(context, settings)
            await anyio.to_thread.run_sync(
                partial(
                    apply_files,
                    desired,
                    expected={
                        Path(row.identity): row.before
                        for row in plan.resources
                        if row.kind == FileResourceKind.FILE
                    },
                    modes=dict.fromkeys(desired, 0o755),
                )
            )
        return Result(
            outcome=Outcome.CHANGED, message="Python tools published", resources=plan.resources
        )

    def _publish(self, candidate: Path, folder: Path, before: str | None) -> None:
        current = self.installed(folder)
        if (None if current is None else current[0]) != before:
            raise ValueError("The installed tools changed during preparation")
        with private_directory(folder.parent, create=False) as parent:
            with private_directory(candidate.parent, create=False) as source:
                if current is None:
                    rename_new(source, candidate.name, parent, folder.name)
                else:
                    # Both paths are within the same private directory tree.
                    temporary = folder.with_name(candidate.parent.name + "-environment")
                    rename_new(source, candidate.name, parent, temporary.name)
                    exchange(parent, temporary.name, folder.name)
                    if self.installed(temporary) != current:
                        exchange(parent, temporary.name, folder.name)
                        raise ValueError(f"Concurrent tool changes. Review {temporary}")
                    remove_recorded(temporary, record_tree(temporary))
                    temporary.rmdir()
                os.fsync(parent)

    def removal(self, settings: PluginSettings, context: PluginContext) -> Plan:
        folder = destination(context)
        current = self.installed(folder)
        if current is None:
            return Plan(outcome=Outcome.NO_CHANGES, summary="The current Python tools are absent")
        resources = []
        for path, content in self.wrappers(context, settings).items():
            candidate = file_removal(path)
            if candidate.resources:
                (row,) = candidate.resources
                if row.before != hashlib.sha256(content).hexdigest():
                    raise ValueError(f"Review the independently configured command {path}")
                resources.append(row)
        resources.append(
            Resource(
                kind=FileResourceKind.DIRECTORY,
                identity=str(folder),
                ownership=ResourceOwnership.PREEXISTING,
                before=current[1],
                effect=ResourceEffect.REMOVE,
            )
        )
        return Plan(
            summary="Remove the current Python tools and listed wrappers", resources=resources
        )

    async def plan_removal(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        return await anyio.to_thread.run_sync(self.removal, settings, self._context(context))

    async def execute_removal(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
        context: PluginContext,
    ) -> Result:
        def remove() -> None:
            if self.removal(settings, context) != plan:
                raise ValueError("The reviewed tool files changed")
            for row in plan.resources:
                path = Path(row.identity)
                if row.kind == FileResourceKind.FILE:
                    candidate = file_removal(path)
                    if (
                        candidate.resources != [row]
                        or remove_file(path, candidate).outcome is not Outcome.CHANGED
                    ):
                        raise ValueError(f"The command changed during removal: {path}")
                else:
                    records = record_tree(path)
                    current = self.installed(path)
                    if current is None or current[1] != row.before:
                        raise ValueError("The tool environment changed during removal")
                    remove_recorded(path, records)
                    path.rmdir()

        await anyio.to_thread.run_sync(remove)
        return await self.observe_removal(plan, settings, inputs, context)

    async def observe_removal(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        good = await anyio.to_thread.run_sync(
            lambda: all(not os.path.lexists(r.identity) for r in plan.resources)
        )
        return Result.observed(
            outcome=Outcome.COMPLETE if good else Outcome.PARTIAL,
            message="Tool removal verified" if good else "A reviewed target still exists",
            resources=plan.resources,
        )

    async def observe_tools(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        resolved = self._context(context)
        folder = destination(resolved)
        current = await anyio.to_thread.run_sync(self.installed, folder)
        verified = (
            current is not None and current[0] == plan.resource(FileResourceKind.DIRECTORY).after
        )
        verified = verified and await anyio.to_thread.run_sync(
            lambda: all(
                (state := observe(Path(row.identity))) is not None
                and (state.sha256, state.mode) == (row.after, row.permissions)
                for row in plan.resources
                if row.kind == FileResourceKind.FILE
            )
        )
        return Result.observed(
            outcome=Outcome.COMPLETE if verified else Outcome.PARTIAL,
            resources=plan.resources,
            message="Python tools verified" if verified else "Inspect the installed tool files",
        )
