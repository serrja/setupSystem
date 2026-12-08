from __future__ import annotations

from typing import Literal

from setup_system.sdk.plugins import (
    Inputs,
    Resource,
    Values,
)
from setup_system_plugin_debian.enums.mode import Mode


class CleanupRequest(Inputs):
    consumer: Literal["cleanup"]
    action: Mode | Literal["inspect", "choices"]
    inputs: Values
    evidence: tuple[Resource, ...] | None = None
