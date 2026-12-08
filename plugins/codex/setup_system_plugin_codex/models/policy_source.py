from __future__ import annotations

from typing import Literal

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class PolicySource(Inputs):
    repository: Literal["serrja/baseRules"]
    document: Literal["docs/engineering.md"]
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
