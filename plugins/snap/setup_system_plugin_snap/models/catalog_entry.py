"""Reviewed Snap Store publisher and package metadata."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_snap.types.catalog_types import (
    Confinement,
    DebianPackageName,
    PublisherValidation,
    SnapName,
    StoreID,
)


class CatalogEntry(Inputs):
    id: SnapName
    title: str = Field(min_length=1, max_length=100)
    source: Literal["https://api.snapcraft.io/v2/snaps/info/"]
    snap_id: StoreID
    publisher_id: StoreID
    publisher: str = Field(min_length=1, max_length=100)
    publisher_validation: PublisherValidation
    channel: Literal["latest/stable"]
    confinement: Confinement
    platforms: tuple[Literal["amd64", "arm64"], ...] = Field(min_length=1, max_length=2)
    debian_packages: tuple[DebianPackageName, ...] = Field(min_length=1, max_length=8)
    removal: str = Field(min_length=1, max_length=1000)
