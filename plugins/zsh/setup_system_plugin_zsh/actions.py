"""Manage the current login's Zsh fragments and preserve shell history."""

from __future__ import annotations

from pathlib import Path

import anyio
from setup_system_plugin_linux.files.file_publication import digest, observe

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import (
    FileResourceKind,
    Inputs,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceOwnership,
    Result,
)
from setup_system.sdk.plugins.context import require_context
from setup_system_plugin_zsh.configuration.settings import Settings
from setup_system_plugin_zsh.models import Startup
from setup_system_plugin_zsh.runtime import (
    _snapshot,
    apply_shell,
    history_directory,
    inspect_shell,
    validate_shell,
)


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    async def plan_startup(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None,
    ) -> Plan:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Zsh settings")
        return await anyio.to_thread.run_sync(
            self.check_startup, settings, Startup.model_validate(inputs.model_dump())
        )

    def check_startup(self, settings: Settings, inputs: Startup) -> Plan:
        status = inspect_shell(settings.executable)
        if not status.zsh:
            return Plan(outcome=Outcome.BLOCKED, summary="Install Zsh first")
        terminal = inputs.environment[0].value if inputs.environment else settings.terminal
        validate_shell(require_context(self.context).io, settings, inputs.flags, terminal)
        return Plan(
            outcome=Outcome.NO_CHANGES, summary="Verified the selected native Zsh startup modes"
        )

    async def plan_configuration(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None,
    ) -> Plan:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Zsh settings")
        return await anyio.to_thread.run_sync(self.configuration, settings)

    def configuration(self, settings: Settings) -> Plan:
        status = inspect_shell(settings.executable)
        if status.zsh is None:
            return Plan(outcome=Outcome.BLOCKED, summary="Install Zsh first")
        desired, _, changes = _snapshot(status, settings)
        rows = []
        for path, data in desired.items():
            original = observe(path)
            rows.append(
                Resource(
                    kind=FileResourceKind.FILE,
                    identity=str(path),
                    ownership=ResourceOwnership.MODIFIED if original else ResourceOwnership.CREATED,
                    before=original.sha256 if original else None,
                    before_permissions=original.mode if original else None,
                    after=digest(data),
                    permissions=original.mode if original else 0o600,
                    cleanup=original is None,
                )
            )
        history = history_directory(status)
        existing = history.exists()
        rows.append(
            Resource(
                kind=FileResourceKind.DIRECTORY,
                identity=str(history),
                ownership=ResourceOwnership.PREEXISTING if existing else ResourceOwnership.CREATED,
                before="present" if existing else None,
                after="present",
                cleanup=False,
            )
        )
        return Plan(
            summary="Configure Zsh startup fragments. Your login shell and history are preserved.",
            resources=rows,
            outcome=Outcome.READY if changes or not existing else Outcome.NO_CHANGES,
        )

    async def execute_configuration(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
        context: PluginContext,
    ) -> Result:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Zsh settings")
        return await anyio.to_thread.run_sync(self.configure, settings, plan)

    def configure(self, settings: Settings, plan: Plan) -> Result:
        files = [r for r in plan.resources if r.kind == FileResourceKind.FILE]
        directory = next(r for r in plan.resources if r.kind == FileResourceKind.DIRECTORY)
        if Path(directory.identity).exists() != (directory.before == "present"):
            return Result(
                outcome=Outcome.BLOCKED, message="History directory changed after preview"
            )
        current = {Path(r.identity): observe(Path(r.identity)) for r in files}
        if any(
            (state.sha256 if state else None) != r.before
            or (state.mode if state else None) != r.before_permissions
            for r, state in zip(files, current.values(), strict=True)
        ):
            return Result(outcome=Outcome.BLOCKED, message="Shell startup files changed")
        apply_shell(require_context(self.context).io, settings, reviewed=current)
        return Result(
            outcome=Outcome.CHANGED,
            message="Zsh configuration published",
            resources=plan.resources,
        )

    async def observe_configuration(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        def matches() -> bool:
            return all(
                (state := observe(Path(r.identity)))
                and state.sha256 == r.after
                and state.mode == r.permissions
                for r in plan.resources
                if r.kind == FileResourceKind.FILE
            ) and all(
                Path(r.identity).is_dir() and not Path(r.identity).is_symlink()
                for r in plan.resources
                if r.kind == FileResourceKind.DIRECTORY
            )

        ok = await anyio.to_thread.run_sync(matches)
        return Result.observed(
            outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
            message="Shell fragment readback complete" if ok else "Shell fragments differ",
            resources=plan.resources if ok else [],
        )
