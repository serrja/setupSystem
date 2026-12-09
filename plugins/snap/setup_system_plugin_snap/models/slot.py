from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_snap.models.socket_attributes import SocketAttributes


class Slot(BaseModel):
    snap: str
    interface: str
    attrs: SocketAttributes = Field(default_factory=SocketAttributes)
