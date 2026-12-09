"""Load the selected native provider independently of the plugin action catalog."""

from __future__ import annotations

from importlib.metadata import entry_points
from typing import cast

from setup_system.errors.catalog import ERROR_PLUGIN_LOAD_FAILED
from setup_system.runtime.provider_selection import ProviderSelection
from setup_system.sdk.environment.native_mechanics import NativeMechanics, NativeMechanicsFactory
from setup_system.sdk.errors import SetupError


def native_mechanics(
    selection: ProviderSelection, enabled: set[str] | None = None
) -> NativeMechanics | None:
    candidates = {}
    for point in entry_points(group="setup_system.native"):
        if enabled is not None and point.name not in enabled:
            continue
        if point.name in candidates:
            raise SetupError(ERROR_PLUGIN_LOAD_FAILED, "Duplicate native provider identity")
        candidates[point.name] = point
    selected = selection.choose("system.native", candidates)
    if selected is None:
        return None
    point = selected[1]
    try:
        factory = cast(NativeMechanicsFactory, point.load())
        return factory()
    except Exception as error:
        raise SetupError(ERROR_PLUGIN_LOAD_FAILED, point.name) from error
