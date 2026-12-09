"""Immutable structured input for extensions and system capabilities."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Inputs(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
        allow_inf_nan=False,
        revalidate_instances="always",
    )
