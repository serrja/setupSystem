from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class FileState(Inputs):
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    mode: int = Field(ge=0, le=0o777)
    uid: int = Field(ge=0)
    gid: int = Field(ge=0)
