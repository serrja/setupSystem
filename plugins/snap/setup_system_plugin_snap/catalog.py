"""Index the administrator-reviewed Snap catalog."""

from __future__ import annotations

from setup_system_plugin_snap.models.catalog_entry import CatalogEntry


def catalog(rows: tuple[CatalogEntry, ...]) -> dict[str, CatalogEntry]:
    result = {row.id: row for row in rows}
    if len(result) != len(rows) or len({r.snap_id for r in rows}) != len(rows):
        raise ValueError("The Snap catalog contains ambiguous entries")
    return result
