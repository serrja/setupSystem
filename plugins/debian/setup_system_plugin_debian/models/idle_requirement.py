"""Validated package records consumed by the Debian APT backend."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class IdleRequirement(Inputs):
    service: str = Field(pattern=r"^[a-zA-Z0-9_-]+\.service$")
    processes: tuple[Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]+$")], ...] = Field(max_length=8)
