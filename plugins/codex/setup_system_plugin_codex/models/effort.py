from __future__ import annotations

from pydantic import BaseModel, Field


class Effort(BaseModel):
    reasoning_effort: str = Field(max_length=64, alias="reasoningEffort")
