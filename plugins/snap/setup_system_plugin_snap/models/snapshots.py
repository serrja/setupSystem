from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from setup_system_plugin_snap.models.snapshot_set import SnapshotSet


class Snapshots(BaseModel):
    type: Literal["sync"]
    result: list[SnapshotSet] = Field(max_length=4096)
