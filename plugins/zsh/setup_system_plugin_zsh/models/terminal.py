from __future__ import annotations

from typing import Literal

from pydantic import Field

from setup_system_plugin_zsh.models.environment_value import EnvironmentValue


class Terminal(EnvironmentValue):
    name: Literal["TERM"] = Field(
        default="TERM",
        description="Set the approved terminal environment variable for this invocation.",
    )
    value: Literal["xterm-256color", "xterm", "dumb"] = Field(
        default="xterm-256color",
        description="Choose the terminal value presented to the shell during this check.",
    )
