from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import (
    Inputs,
)


class Artifact(Inputs):
    version: str
    member: str
    url: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    binary_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
