from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_snap.models.channel import Channel
from setup_system_plugin_snap.models.download import Download
from setup_system_plugin_snap.types.catalog_types import Confinement


class Entry(BaseModel):
    channel: Channel
    revision: int
    version: str
    confinement: Confinement
    download: Download
    manifest: str = Field(alias="snap-yaml", max_length=256000)
