from __future__ import annotations

from pydantic import BaseModel


class Channel(BaseModel):
    architecture: str
    name: str
    risk: str
    track: str
