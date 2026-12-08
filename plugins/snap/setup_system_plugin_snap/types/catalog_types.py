"""Typed Snap catalog identities."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

SnapName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")]
StoreID = Annotated[str, Field(pattern=r"^[0-9A-Za-z]{32}$")]
DebianPackageName = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9+.-]{0,127}$")]
PublisherValidation = Literal["verified", "unproven"]
Confinement = Literal["strict", "classic"]
CatalogIdentity = tuple[str, str, PublisherValidation, Confinement]
