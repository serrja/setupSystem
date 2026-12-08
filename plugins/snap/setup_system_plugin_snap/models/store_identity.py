from __future__ import annotations

from pydantic import BaseModel

from setup_system_plugin_snap.models.publisher import Publisher


class StoreIdentity(BaseModel):
    publisher: Publisher
