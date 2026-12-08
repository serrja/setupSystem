from __future__ import annotations

from pydantic import Field

from setup_system.sdk.configuration import PluginSettings


class Settings(PluginSettings):
    choice_limit: int = Field(
        default=100,
        gt=0,
        description="Maximum suggestions per search. Filter to see additional candidates.",
    )
