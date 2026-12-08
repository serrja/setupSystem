from __future__ import annotations

from pydantic import BaseModel


class Publisher(BaseModel):
    id: str
    validation: str = ""
