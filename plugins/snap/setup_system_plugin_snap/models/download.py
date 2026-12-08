from __future__ import annotations

from pydantic import BaseModel, Field


class Download(BaseModel):
    sha3: str = Field(alias="sha3-384", pattern=r"^[a-f0-9]{96}$")
