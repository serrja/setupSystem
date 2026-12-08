"""Installed metadata and trusted extension factory boundary."""

from __future__ import annotations

from .factory_loader import load_factory
from .metadata_reader import discover_plugins

__all__ = (
    "discover_plugins",
    "load_factory",
)
