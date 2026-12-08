"""Import a trusted factory only after discovery and catalog validation."""

from __future__ import annotations

from importlib.metadata import EntryPoint
from typing import cast

from setup_system.errors.catalog import ERROR_PLUGIN_LOAD_FAILED
from setup_system.models.plugin_candidate import PluginCandidate
from setup_system.sdk.errors import SetupError
from setup_system.sdk.plugins import Plugin, PluginDefinition


def load_factory(candidate: PluginCandidate) -> tuple[Plugin, PluginDefinition]:
    try:
        loaded = EntryPoint(candidate.plugin_id, candidate.entry_point, candidate.group).load()
        if not callable(loaded):
            raise SetupError(ERROR_PLUGIN_LOAD_FAILED)
        factory = cast(Plugin, loaded)
        definition = factory(None)
        if not isinstance(definition, PluginDefinition):
            raise SetupError(ERROR_PLUGIN_LOAD_FAILED)
    except SetupError:
        raise
    except Exception as error:
        raise SetupError(ERROR_PLUGIN_LOAD_FAILED) from error
    return factory, definition
