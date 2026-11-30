"""Hyprland workstation configuration and Debian packages."""

from __future__ import annotations

import sys
from importlib.resources import files as package_files
from pathlib import Path

from setup_system_debian_platform import xkb
from setup_system_desktop_theme.rendering import desktop_context, render_desktop
from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import ResourceOwnership
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.operations.files.directories import user_directories
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.services import ActionServices

from setup_plugin_hyprland.enums import PluginAction, ResourceKind
from setup_plugin_hyprland.models import Display
from setup_plugin_hyprland.settings import Settings

from .displays import discover_outputs, validate_layouts
from .models import MonitorLayout

FOLDER = Path(str(package_files("setup_plugin_hyprland").joinpath("resources")))


class PluginActions(ActionServices):
    executable = "/usr/bin/Hyprland"

    package_folder = FOLDER

    def mode(self, path: Path) -> int:
        return 0o700 if path.suffix in {".sh", ".py"} or path.name == "start-hyprland" else 0o600

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        if not isinstance(settings, Settings):
            raise ValueError("Expected Hyprland settings.")
        paths = user_directories()
        directory = paths["config"] / "hypr/setup-system"
        context = desktop_context(paths)
        if action_id == PluginAction.SAVE_MONITOR:
            if not isinstance(inputs, Display):
                raise ValueError("Expected a reviewed monitor layout.")
            layout = MonitorLayout.model_validate(inputs.model_dump())
            validate_layouts(self.io, (layout,))
            return {directory / "monitors.lua": (layout.rule() + "\n").encode()}
        xkb.validate_layouts(settings.keyboard)
        context.update(
            effects="true" if settings.effects else "false",
            rounding=settings.rounding,
            keyboard=",".join(settings.keyboard),
        )
        assets = FOLDER / "assets"
        result = {
            directory / name: render_desktop(assets / name, context)
            for name in (
                "profile.lua",
                "hypridle.conf",
                "keys.txt",
                "mako.conf",
                "power.sh",
                "session.sh",
                "screenshot.sh",
                "wallpaper.svg",
                "wofi.conf",
            )
        }
        for name, dest in {
            "start-hyprland.sh": paths["data"] / "setup-system/bin/start-hyprland",
            "hyprland.lua": paths["config"] / "hypr/hyprland.lua",
            "hyprland-portals.conf": paths["config"] / "xdg-desktop-portal/hyprland-portals.conf",
            "60-setup-system-fonts.conf": paths["config"]
            / "fontconfig/conf.d/60-setup-system-fonts.conf",
            "hypr-keyboard.lua": directory / "keyboard.lua",
        }.items():
            result[dest] = render_desktop(assets / name, context)
        return result

    async def plan_monitor_test(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None,
    ) -> Plan:
        return await run_sync(self.monitor_test, Display.model_validate(inputs.model_dump()))

    def monitor_test(self, inputs: Display) -> Plan:
        selected = MonitorLayout.model_validate(inputs.model_dump())
        (original,) = validate_layouts(self.io, (selected,))
        if original == selected:
            return Plan(outcome=Outcome.NO_CHANGES, summary="Output already uses this mode.")
        return Plan(
            summary=f"Test {selected.output} at {selected.mode} for twelve seconds.",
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
        return await run_sync(self.test_monitor, Display.model_validate(inputs.model_dump()), plan)

    def test_monitor(self, inputs: Display, plan: Plan) -> Result:
        self.io.command(
            [sys.executable, "-I", "-B", "-m", "setup_plugin_hyprland.displays"],
            input=inputs.model_dump_json(),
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
        facts = await run_sync(discover_outputs, self.io)
        restored = any(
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
    ) -> list[str]:
        if provider == "keyboard":
            names = await run_sync(xkb.keyboard_layouts)
            return [name for name in names if query.casefold() in name][:128]
        if provider not in ("outputs", "modes"):
            return []
        outputs = await run_sync(discover_outputs, self.io)
        options = (
            {x.current.output for x in outputs}
            if provider == "outputs"
            else {mode for x in outputs for mode in x.modes}
        )
        return sorted(x for x in options if query.casefold() in x.casefold())[:128]
