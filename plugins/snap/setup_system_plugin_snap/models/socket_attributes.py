from __future__ import annotations

from pydantic import BaseModel, Field


class SocketAttributes(BaseModel):
    content: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}$")
