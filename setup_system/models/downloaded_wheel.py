"""A fully stored and hashed wheel."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from setup_system.sdk.types import PathAbs, PositiveIntValue
from setup_system.types.sha256_digest import Sha256Digest


class DownloadedWheel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: PathAbs
    sha256: Sha256Digest
    size_bytes: PositiveIntValue
