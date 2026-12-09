"""Stable extension identity and environment prefix."""

from __future__ import annotations

from collections.abc import Iterable

from setup_system.sdk.types.plugin_id import validate_plugin_id


def plugin_env_prefix(plugin_id: str) -> str:
    return "SETUP_SYSTEM_PLUGIN_" + validate_plugin_id(plugin_id).replace("-", "_").upper() + "_"


def validate_prefixes(plugin_ids: Iterable[str]) -> None:
    """Reject both duplicate IDs and collisions such as a-b versus a_b."""
    seen: dict[str, str] = {}
    for plugin_id in plugin_ids:
        prefix = plugin_env_prefix(plugin_id)
        conflict = next(
            (
                name
                for value, name in seen.items()
                if prefix.startswith(value) or value.startswith(prefix)
            ),
            None,
        )
        if conflict is not None:
            raise ValueError(f"Conflicting plugin environment namespaces: {conflict} / {plugin_id}")
        seen[prefix] = plugin_id
