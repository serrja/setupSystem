"""Static package metadata for an installed extension."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from setup_system.sdk import PLUGIN_GROUP
from setup_system.sdk.types.plugin_id import PluginId


class PluginCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    plugin_id: PluginId
    distribution: str = Field(min_length=1)
    version: str = Field(min_length=1)
    entry_point: str = Field(min_length=1, pattern=r"^[\w.]+:[\w.]+$")
    group: str = PLUGIN_GROUP
