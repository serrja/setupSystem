"""Normalized field metadata ready for a presentation adapter."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from setup_system.sdk.enums.editor_kind import EditorKind
from setup_system.sdk.models.ui_hints import UIHints


class FieldSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: EditorKind
    title: str = ""
    description: str = ""
    nullable: bool = False
    enum: tuple[str | int, ...] = ()
    default: JsonValue = None
    items: FieldSpec | None = None
    properties: dict[str, FieldSpec] = Field(default_factory=dict)
    ui: UIHints = Field(default_factory=UIHints)
    required: frozenset[str] = frozenset()
    minimum_length: int | None = None
    minimum_items: int | None = None
    maximum_length: int | None = None
    maximum_items: int | None = None
    minimum: float | None = None
    maximum: float | None = None

    @property
    def order(self) -> int:
        return self.ui.order
