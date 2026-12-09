"""Discover connected outputs and temporarily preview validated monitor settings."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from threading import Event
from types import FrameType

import anyio
from pydantic import JsonValue, TypeAdapter

from setup_system.sdk.processes import ThreadIO
from setup_system.standalone import run_native
from setup_system_plugin_hyprland.models.output_facts import OutputFacts as OutputFacts
from setup_system_plugin_hyprland.models.output_status import OutputStatus as OutputStatus

from .configuration.settings import Settings
from .models import DisplayOutput, MonitorLayout
from .models.monitor_preview import MonitorPreview


def _hyprctl(io: ThreadIO, settings: Settings | MonitorPreview, *args: str) -> str:
    if os.geteuid() == 0 or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        raise ValueError("Monitor layout needs a running user Hyprland session")
    try:
        result = io.command(
            [str(settings.hyprctl), *args],
            timeout=settings.timeout_seconds
            if isinstance(settings, Settings)
            else settings.command_timeout,
            max_output_bytes=settings.ipc_capture_bytes
            if isinstance(settings, Settings)
            else settings.capture_bytes,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Hyprland monitor control is unavailable") from exc
    except subprocess.SubprocessError as exc:
        raise RuntimeError("Hyprland did not return the requested monitor information") from exc
    if result.returncode:
        raise RuntimeError("Hyprland did not return the requested monitor information")
    return result.stdout.strip()


def discover_outputs(
    io: ThreadIO,
    settings: Settings | MonitorPreview,
) -> tuple[DisplayOutput, ...] | None:
    """Expose only active, addressable outputs with advertised modes."""
    result: list[DisplayOutput] = []
    for row in TypeAdapter(tuple[dict[str, JsonValue], ...]).validate_json(
        _hyprctl(io, settings, "-j", "monitors")
    ):
        status = OutputStatus.model_validate(row)
        if status.disabled or status.mirror != "none":
            continue
        facts = OutputFacts.model_validate(row)
        modes = tuple(mode.removesuffix("Hz") for mode in facts.modes)
        resolution = f"{facts.width}x{facts.height}"
        candidates = [m for m in modes if m.partition("@")[0] == resolution]
        if not candidates:
            continue
        closest = min(candidates, key=lambda m: abs(float(m.partition("@")[2]) - facts.refresh))
        layout = MonitorLayout(
            output=facts.name, mode=closest, scale=facts.scale, x=facts.x, y=facts.y
        )
        result.append(DisplayOutput(current=layout, modes=modes))
    return tuple(result) if result else None


def validate_layouts(
    io: ThreadIO, settings: Settings | MonitorPreview, layouts: tuple[MonitorLayout, ...]
) -> tuple[MonitorLayout, ...]:
    if not layouts:
        return ()
    rows = discover_outputs(io, settings)
    if rows is None:
        raise ValueError("The active session has no available outputs")
    current = {item.current.output: item for item in rows}
    if len(layouts) != len({layout.output for layout in layouts}):
        raise ValueError("An output can only appear once in a monitor layout")
    for layout in layouts:
        observed = current.get(layout.output)
        if observed is None or layout.mode not in observed.modes:
            raise ValueError(
                f"Output or mode is no longer available: {layout.output} {layout.mode}"
            )

    return tuple(current[layout.output].current for layout in layouts)


def _matches(
    io: ThreadIO, settings: Settings | MonitorPreview, layouts: tuple[MonitorLayout, ...]
) -> bool:
    rows = discover_outputs(io, settings)
    if rows is None:
        return not layouts
    observed = {item.current.output: item.current for item in rows}
    return all(observed.get(layout.output) == layout for layout in layouts)


def _wait_for(
    io: ThreadIO, settings: Settings | MonitorPreview, layouts: tuple[MonitorLayout, ...]
) -> bool:
    deadline = time.monotonic() + settings.settle_seconds
    while not _matches(io, settings, layouts):
        if time.monotonic() >= deadline:
            return False
        time.sleep(settings.poll_seconds)
    return True


def _preview(io: ThreadIO, settings: MonitorPreview, stopped: Event) -> None:
    layouts = (settings.layout,)
    original = validate_layouts(io, settings, layouts)
    if not layouts:
        raise ValueError("Select an output to preview")
    try:
        if _hyprctl(io, settings, "eval", "\n".join(layout.rule() for layout in layouts)) != "ok":
            raise RuntimeError("The compositor refused the preview layout")
        if not _wait_for(io, settings, layouts):
            raise RuntimeError("The connected outputs did not switch to the requested layout")
        if stopped.wait(settings.preview_seconds):
            raise RuntimeError("Monitor preview interrupted")
    finally:
        if _hyprctl(io, settings, "reload") != "ok":
            raise RuntimeError("Could not reload saved monitor settings")
        if not _wait_for(io, settings, original):
            # A client may have changed the live layout since the configuration was saved.
            if _hyprctl(
                io, settings, "eval", "\n".join(layout.rule() for layout in original)
            ) != "ok" or not _wait_for(io, settings, original):
                raise RuntimeError("Monitor recovery could not verify the original outputs")


def preview_layout(request: MonitorPreview, settings_path: Path | None) -> None:
    """Restore the previous layout even on interruption of the dedicated Make task."""

    stopped = Event()

    def interrupted(_number: int, _frame: FrameType | None) -> None:
        stopped.set()

    previous = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGTERM, signal.SIGHUP)}
    try:
        anyio.run(run_native, lambda io: _preview(io, request, stopped), False, None, settings_path)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path)
    arguments = parser.parse_args()
    raw = sys.stdin.buffer.read(4097)
    if len(raw) > 4096:
        sys.exit(1)
    try:
        preview_layout(MonitorPreview.model_validate_json(raw), arguments.env_file)
    except KeyboardInterrupt:
        sys.exit(130)
