"""Validate the package-owned Snap Store catalog and the user's selection."""

from __future__ import annotations

from functools import cache

from pydantic import Field, field_validator

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_snap.configuration.catalog_defaults import CATALOG_ENTRIES
from setup_system_plugin_snap.models.catalog_entry import CatalogEntry
from setup_system_plugin_snap.types.catalog_types import SnapName


@cache
def catalog() -> dict[str, CatalogEntry]:
    rows = CATALOG_ENTRIES
    result = {row.id: row for row in rows}
    if not rows or len(result) != len(rows) or len({r.snap_id for r in rows}) != len(rows):
        raise ValueError("The Snap catalog contains ambiguous entries")
    return result


class Selection(Inputs):
    applications: list[SnapName] = Field(
        min_length=1,
        max_length=24,
        title="Catalog applications",
        description="Select one or more approved applications from the Snap Store catalog.",
        json_schema_extra={"ui": {"widget": "selection_list", "choice_provider": "applications"}},
    )

    @field_validator("applications")
    @classmethod
    def catalog_members(cls, names: list[str]) -> list[str]:
        if len(names) != len(set(names)) or not set(names) <= catalog().keys():
            raise ValueError("Select distinct applications from the packaged catalog")
        return sorted(names)
