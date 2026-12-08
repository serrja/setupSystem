from __future__ import annotations

from pydantic import BaseModel


class AccountIdentity(BaseModel):
    login: str
