"""Discover connected outputs and temporarily preview validated monitor settings."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from threading import Event
from types import FrameType

import anyio
from pydantic import ConfigDict, Field, JsonValue, StrictBool, StrictFloat, StrictInt, TypeAdapter
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO, native_call
from setup_system_sdk.contracts.base import ContractModel

from .models import DisplayOutput, MonitorLayout

PREVIEW_SECONDS = 12


class OutputStatus(ContractModel):
    # hyprctl also returns hardware and renderer metadata outside the workstation contract.
    model_config = ConfigDict(extra="ignore")
    disabled: StrictBool = False
    mirror: str = Field(default="none", alias="mirrorOf")


class OutputFacts(OutputStatus):
    name: str
    width: StrictInt = Field(gt=0)
    height: StrictInt = Field(gt=0)
    refresh: StrictFloat = Field(alias="refreshRate", gt=0)
    modes: tuple[str, ...] = Field(alias="availableModes")
    scale: StrictFloat
    x: StrictInt
    y: StrictInt


def _hyprctl(io: WorkerThreadIO, *args: str) -> str:
    if os.geteuid() == 0 or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        raise ValueError("Monitor layout needs a running user Hyprland session")
    try:
        result = io.command(["/usr/bin/hyprctl", *args], timeout=4, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Hyprland monitor control is unavailable") from exc
    except subprocess.SubprocessError as exc:
        raise RuntimeError("Hyprland did not return the requested monitor information") from exc
    if result.returncode or len(result.stdout) > 262144:
        raise RuntimeError("Hyprland did not return the requested monitor information")
    return result.stdout.strip()


def discover_outputs(
    io: WorkerThreadIO,
) -> tuple[DisplayOutput, ...]:
    """Expose only active, addressable outputs with advertised modes."""
    result: list[DisplayOutput] = []
    for row in TypeAdapter(tuple[dict[str, JsonValue], ...]).validate_json(
        _hyprctl(io, "-j", "monitors")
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
    return tuple(result)


def validate_layouts(
    io: WorkerThreadIO, layouts: tuple[MonitorLayout, ...]
) -> tuple[MonitorLayout, ...]:
    if not layouts:
        return ()
    current = {item.current.output: item for item in discover_outputs(io)}
    if len(layouts) != len({layout.output for layout in layouts}):
        raise ValueError("An output can only appear once in a monitor layout")
    for layout in layouts:
        observed = current.get(layout.output)
        if observed is None or layout.mode not in observed.modes:
            raise ValueError(
                f"Output or mode is no longer available: {layout.output} {layout.mode}"
            )

    return tuple(current[layout.output].current for layout in layouts)


def _matches(io: WorkerThreadIO, layouts: tuple[MonitorLayout, ...]) -> bool:
    observed = {item.current.output: item.current for item in discover_outputs(io)}
    return all(observed.get(layout.output) == layout for layout in layouts)


def _wait_for(io: WorkerThreadIO, layouts: tuple[MonitorLayout, ...]) -> bool:
    deadline = time.monotonic() + 2
    while not _matches(io, layouts):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)
    return True


def _preview(io: WorkerThreadIO, layouts: tuple[MonitorLayout, ...], stopped: Event) -> None:
    original = validate_layouts(io, layouts)
    if not layouts:
        raise ValueError("Select an output to preview")
    try:
        if _hyprctl(io, "eval", "\n".join(layout.rule() for layout in layouts)) != "ok":
            raise RuntimeError("The compositor refused the preview layout")
        if not _wait_for(io, layouts):
            raise RuntimeError("The connected outputs did not switch to the requested layout")
        if stopped.wait(PREVIEW_SECONDS):
            raise RuntimeError("Monitor preview interrupted")
    finally:
        if _hyprctl(io, "reload") != "ok":
            raise RuntimeError("Could not reload saved monitor settings")
        if not _wait_for(io, original):
            # A client may have changed the live layout since the configuration was saved.
            if _hyprctl(
                io, "eval", "\n".join(layout.rule() for layout in original)
            ) != "ok" or not _wait_for(io, original):
                raise RuntimeError("Monitor recovery could not verify the original outputs")


def preview_layout(layouts: tuple[MonitorLayout, ...]) -> None:
    """Restore the previous layout even on interruption of the dedicated Make task."""

    stopped = Event()

    def interrupted(_number: int, _frame: FrameType | None) -> None:
        stopped.set()

    previous = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGTERM, signal.SIGHUP)}
    try:
        anyio.run(native_call, lambda io: _preview(io, layouts, stopped))
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    raw = sys.stdin.buffer.read(4097)
    if len(raw) > 4096:
        sys.exit(2)
    preview_layout((MonitorLayout.model_validate_json(raw),))
