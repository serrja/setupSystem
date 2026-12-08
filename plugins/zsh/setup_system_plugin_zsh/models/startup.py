from __future__ import annotations

from typing import Literal

from pydantic import Field

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_zsh.models.terminal import Terminal


class Startup(Inputs):
    flags: tuple[Literal["-c", "-ic", "-lic"], ...] = Field(
        default=("-c", "-ic", "-lic"),
        min_length=1,
        max_length=3,
        description="Native startup modes to verify in an isolated home.",
    )
    environment: tuple[Terminal, ...] = Field(
        default=(), max_length=1, description="Terminal settings for this check."
    )
