from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from setup_system_plugin_regional.types.regional_kind import RegionalKind


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    setting: RegionalKind
    value: str
    before: str | None
    boot: str
