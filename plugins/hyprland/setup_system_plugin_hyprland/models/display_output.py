from __future__ import annotations

from setup_system.sdk.plugins import ContractModel
from setup_system_plugin_hyprland.models.monitor_layout import MonitorLayout
from setup_system_plugin_hyprland.types.advertised_mode import AdvertisedMode


class DisplayOutput(ContractModel):
    current: MonitorLayout
    modes: tuple[AdvertisedMode, ...]
