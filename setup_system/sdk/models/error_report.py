"""Diagnostic text already cleaned for display on any terminal."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from setup_system.sdk.enums.error_area import ErrorArea


class ErrorReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str
    code: str | None = None
    area: ErrorArea | None = None
    fields: tuple[tuple[tuple[str | int, ...], str], ...] = ()
