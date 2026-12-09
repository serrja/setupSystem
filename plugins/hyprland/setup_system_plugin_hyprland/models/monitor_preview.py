"""A reviewed display layout and the settings needed to restore it."""

from __future__ import annotations

from setup_system.sdk.plugins import Inputs
from setup_system.sdk.types import PathAbs, PositiveFloatValue, PositiveIntValue
from setup_system_plugin_hyprland.models.monitor_layout import MonitorLayout


class MonitorPreview(Inputs):
    layout: MonitorLayout
    hyprctl: PathAbs
    command_timeout: PositiveFloatValue
    capture_bytes: PositiveIntValue
    preview_seconds: PositiveFloatValue
    settle_seconds: PositiveFloatValue
    poll_seconds: PositiveFloatValue
