"""Read standard distribution metadata without importing plugin implementations."""

from __future__ import annotations

from importlib import metadata

from pydantic import BaseModel, ConfigDict

from setup_system.sdk.settings import validate_plugin_id, validate_prefixes


class PluginCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    plugin_id: str
    distribution: str
    version: str
    entry_point: str


class DiscoveryError(RuntimeError):
    """Malformed or ambiguous installed plugin metadata."""


def discover_plugins() -> tuple[PluginCandidate, ...] | None:
    """None means that no installed distribution advertises a plugin.

    Metadata only: callers must separately approve trust before loading a factory.
    """
    found: list[PluginCandidate] = []
    for distribution in metadata.distributions():
        for entry in distribution.entry_points:
            if entry.group != "setup_system.plugins":
                continue
            name = distribution.metadata.get("Name")
            version = distribution.version
            if not name or not version:
                raise DiscoveryError("A plugin distribution has incomplete metadata")
            try:
                identity = validate_plugin_id(entry.name)
            except ValueError as error:
                raise DiscoveryError("An installed plugin has an invalid entry-point ID") from error
            found.append(
                PluginCandidate(
                    plugin_id=identity, distribution=name, version=version, entry_point=entry.value
                )
            )
    try:
        validate_prefixes(item.plugin_id for item in found)
    except ValueError as error:
        raise DiscoveryError("Installed plugin IDs or environment prefixes conflict") from error
    return tuple(sorted(found, key=lambda item: item.plugin_id)) if found else None


__all__ = ["DiscoveryError", "PluginCandidate", "discover_plugins"]
