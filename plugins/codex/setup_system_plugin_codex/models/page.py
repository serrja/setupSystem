from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_codex.models.model import Model


class Page(BaseModel):
    data: list[Model] = Field(max_length=100)
    next_cursor: str | None = Field(default=None, alias="nextCursor")
