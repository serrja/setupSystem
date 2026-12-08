from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import (
    Inputs,
)


class CleanupInput(Inputs):
    packages: list[str] = Field(min_length=1, max_length=64)
