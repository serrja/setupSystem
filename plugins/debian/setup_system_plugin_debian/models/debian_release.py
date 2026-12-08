"""Validated package records consumed by the Debian APT backend."""

from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class DebianRelease(Inputs):
    github: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*/[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
    asset: dict[str, str]
