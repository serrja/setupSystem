from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_snap.models.entry import Entry
from setup_system_plugin_snap.models.store_identity import StoreIdentity
from setup_system_plugin_snap.types.catalog_types import SnapName


class Document(BaseModel):
    name: SnapName
    snap_id: str = Field(alias="snap-id")
    snap: StoreIdentity
    channels: list[Entry] = Field(alias="channel-map", max_length=512)
