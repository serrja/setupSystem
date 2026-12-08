from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_snap.models.saved import Saved


class SnapshotSet(BaseModel):
    id: int = Field(gt=0)
    snapshots: list[Saved]
