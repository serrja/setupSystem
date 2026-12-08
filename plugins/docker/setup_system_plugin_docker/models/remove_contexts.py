from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import (
    Inputs,
)
from setup_system_plugin_docker.types.program_configuration_context_name import ContextName


class RemoveContexts(Inputs):
    names: list[ContextName] = Field(
        min_length=1,
        max_length=32,
        description="Enter the exact inactive Docker context names.",
    )
