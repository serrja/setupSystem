from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    reason: str
    requires_verified_editor: bool = False
