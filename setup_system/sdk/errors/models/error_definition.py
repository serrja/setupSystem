"""Immutable public error identity."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from setup_system.sdk.enums.error_area import ErrorArea


class ErrorDefinition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    area: ErrorArea
    message: str
