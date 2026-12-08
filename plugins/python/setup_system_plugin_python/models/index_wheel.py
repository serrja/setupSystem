from __future__ import annotations

from pydantic import BaseModel


class IndexWheel(BaseModel):
    url: str
    hashes: dict[str, str]
