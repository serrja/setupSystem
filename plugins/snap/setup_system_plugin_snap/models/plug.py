from __future__ import annotations

from pydantic import Field

from setup_system_plugin_snap.models.socket_attributes import SocketAttributes


class Plug(SocketAttributes):
    interface: str | None = None
    provider: str | None = Field(default=None, alias="default-provider")
