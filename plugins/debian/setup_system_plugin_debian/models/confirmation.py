from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from setup_system_plugin_debian.enums.mode import Mode


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    mode: Mode
    selected: list[str] = Field(min_length=1, max_length=64)
    caller_uid: int = Field(gt=0)
    config_home: str
    expected: str = Field(pattern=r"^[a-f0-9]{64}$")
