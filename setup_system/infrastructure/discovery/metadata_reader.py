"""Read and validate metadata without importing plugins."""

from __future__ import annotations

from importlib.metadata import Distribution, EntryPoint, distributions

from packaging.version import Version
from pydantic import ValidationError

from setup_system.errors.catalog import (
    ERROR_PLUGIN_IDENTIFIER_DUPLICATE,
    ERROR_PLUGIN_METADATA_INVALID,
)
from setup_system.models.plugin_candidate import PluginCandidate
from setup_system.sdk import PLUGIN_GROUP
from setup_system.sdk.configuration import validate_prefixes
from setup_system.sdk.errors import SetupError


def _candidate(distribution: Distribution, entry: EntryPoint) -> PluginCandidate:
    name = distribution.metadata.get("Name")
    version = distribution.version
    if not name or not version:
        raise SetupError(ERROR_PLUGIN_METADATA_INVALID)
    try:
        return PluginCandidate(
            plugin_id=entry.name,
            distribution=name,
            version=str(Version(version)),
            entry_point=entry.value,
        )
    except (ValueError, ValidationError) as error:
        raise SetupError(ERROR_PLUGIN_METADATA_INVALID) from error


def discover_plugins() -> tuple[PluginCandidate, ...] | None:
    found = [
        _candidate(distribution, entry)
        for distribution in distributions()
        for entry in distribution.entry_points.select(group=PLUGIN_GROUP)
    ]
    try:
        validate_prefixes(item.plugin_id for item in found)
    except ValueError as error:
        raise SetupError(ERROR_PLUGIN_IDENTIFIER_DUPLICATE) from error
    return tuple(sorted(found, key=lambda item: item.plugin_id)) if found else None
