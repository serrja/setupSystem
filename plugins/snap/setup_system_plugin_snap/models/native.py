from __future__ import annotations

from pydantic import BaseModel

from setup_system_plugin_snap.models.publisher import Publisher
from setup_system_plugin_snap.types.catalog_types import Confinement


class Native(BaseModel):
    name: str
    id: str = ""
    revision: str
    version: str
    status: str
    publisher: Publisher | None = None
    confinement: Confinement = "strict"
    devmode: bool = False
    trymode: bool = False
