from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_snap.types.catalog_types import Confinement, SnapName


class Revision(Inputs):
    name: SnapName
    snap_id: str = Field(pattern=r"^[a-zA-Z0-9]{32}$")
    revision: int = Field(gt=0)
    version: str = Field(min_length=1, max_length=128)
    sha3: str = Field(pattern=r"^[a-f0-9]{96}$")
    confinement: Confinement = "strict"
