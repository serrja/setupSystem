from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_codex.models.effort import Effort


class Model(BaseModel):
    model: str = Field(max_length=160)
    efforts: list[Effort] = Field(max_length=32, alias="supportedReasoningEfforts")
