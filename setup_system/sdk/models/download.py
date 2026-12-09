from __future__ import annotations

from uuid import UUID

from setup_system.sdk.models.inputs import Inputs


class Download(Inputs):
    id: UUID
    filename: str
    sha256: str
    size_bytes: int
