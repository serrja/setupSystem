"""Hyprland workstation configuration and Debian packages."""

from __future__ import annotations

import sys
from pathlib import Path

import anyio
from setup_system_debian_platform import xkb
from setup_system_plugin_linux.files.directories import user_directories

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors.choices import UnknownChoiceProviderError
from setup_system.sdk.plugins import (
    Inputs,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceOwnership,
    Result,
)
from setup_system.sdk.plugins.context import require_context
from setup_system_plugin_hyprland.configuration.settings import Settings
from setup_system_plugin_hyprland.enums import PluginAction, ResourceKind
from setup_system_plugin_hyprland.models import Display

from .displays import discover_outputs, validate_layouts
from .models import MonitorLayout
from .models.monitor_preview import MonitorPreview


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    def mode(self, path: Path) -> int:
        return 0o700 if path.suffix in {".sh", ".py"} or path.name == "start-hyprland" else 0o600

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Hyprland settings.")
        paths = user_directories()
        directory = paths["config"] / "hypr/setup-system"
        if action_id == PluginAction.SAVE_MONITOR:
            if not isinstance(inputs, Display):
                raise ValueError("Expected a reviewed monitor layout.")
            layout = MonitorLayout.model_validate(inputs.model_dump())
            validate_layouts(require_context(self.context).io, settings, (layout,))
            return {directory / "monitors.lua": (layout.rule() + "\n").encode()}
        xkb.validate_layouts(settings.keyboard)
        keyboard = ",".join(settings.keyboard)
        toggle = ', kb_options = "grp:win_space_toggle"' if len(settings.keyboard) > 1 else ""
        effects = "true" if settings.effects else "false"
        config = (
            f'hl.config({{input = {{kb_layout = "{keyboard}"{toggle}}}, '
            f"decoration = {{rounding = {settings.rounding}, blur = {{enabled = {effects}}}}}}})\n"
        )
        # Hyprland resolves Lua modules relative to the main configuration.
        config += (
            'local file = package.searchpath("setup-system.monitors", package.path)\n'
            'if file then require("setup-system.monitors") end\n'
        )
        return {paths["config"] / "hypr/hyprland.lua": config.encode()}

    async def plan_monitor_test(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None,
    ) -> Plan:
        return await anyio.to_thread.run_sync(
            self.monitor_test,
            Settings.model_validate(settings),
            Display.model_validate(inputs.model_dump()),
        )

    def monitor_test(self, settings: Settings, inputs: Display) -> Plan:
        selected = MonitorLayout.model_validate(inputs.model_dump())
        (original,) = validate_layouts(require_context(self.context).io, settings, (selected,))
        if original == selected:
            return Plan(outcome=Outcome.NO_CHANGES, summary="Output already uses this mode.")
        duration = f"{settings.preview_seconds:g} seconds"
        return Plan(
            summary=f"Test {selected.output} at {selected.mode} for {duration}.",
            warnings=["The output may go dark temporarily. The original layout will be restored."],
            resources=[
                Resource(
                    kind=ResourceKind.DISPLAY,
                    identity=selected.output,
                    before=original.model_dump_json(),
                    after=original.model_dump_json(),
                    ownership=ResourceOwnership.MODIFIED,
                )
            ],
        )

    async def execute_monitor_test(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
        context: PluginContext,
    ) -> Result:
        return await anyio.to_thread.run_sync(
            self.test_monitor,
            Settings.model_validate(settings),
            Display.model_validate(inputs.model_dump()),
            plan,
        )

    def test_monitor(self, settings: Settings, inputs: Display, plan: Plan) -> Result:
        context = require_context(self.context)
        argv = [sys.executable, "-I", "-B", "-m", "setup_system_plugin_hyprland.displays"]
        if context.settings_path is not None:
            argv.extend(["--env-file", str(context.settings_path)])
        request = MonitorPreview(
            layout=MonitorLayout.model_validate(inputs.model_dump()),
            hyprctl=settings.hyprctl,
            command_timeout=settings.timeout_seconds,
            capture_bytes=settings.ipc_capture_bytes,
            preview_seconds=settings.preview_seconds,
            settle_seconds=settings.settle_seconds,
            poll_seconds=settings.poll_seconds,
        )
        context.io.command(
            argv,
            input=request.model_dump_json(),
            termination_grace=settings.restore_grace_seconds,
            stream_output=True,
            check=True,
        )
        return Result(
            outcome=Outcome.COMPLETE, message="Temporary test finished.", resources=plan.resources
        )

    async def observe_monitor(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        if not plan.resources and plan.outcome is Outcome.NO_CHANGES:
            return Result(outcome=Outcome.NO_CHANGES, message=plan.summary)
        row = plan.resource(ResourceKind.DISPLAY)
        facts = await anyio.to_thread.run_sync(
            discover_outputs, require_context(self.context).io, Settings.model_validate(settings)
        )
        restored = facts is not None and any(
            output.current.output == row.identity and output.current.model_dump_json() == row.after
            for output in facts
        )
        return Result.observed(
            outcome=Outcome.COMPLETE if restored else Outcome.PARTIAL,
            message="Original output mode restored." if restored else "Inspect the output layout.",
            resources=plan.resources,
        )

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str] | None:
        if provider == "keyboard":
            names = await anyio.to_thread.run_sync(xkb.keyboard_layouts)
            if names is None:
                return None
            return [name for name in names if query.casefold() in name.casefold()] or None
        if provider not in ("outputs", "modes"):
            raise UnknownChoiceProviderError(provider)
        outputs = await anyio.to_thread.run_sync(
            discover_outputs, require_context(self.context).io, Settings.model_validate(settings)
        )
        if outputs is None:
            return None
        options = (
            {x.current.output for x in outputs}
            if provider == "outputs"
            else {mode for x in outputs for mode in x.modes}
        )
        return sorted(x for x in options if query.casefold() in x.casefold()) or None
