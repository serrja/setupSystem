from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Package(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str
    version: str
    architecture: str
    status: str
