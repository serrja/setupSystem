"""Debian desktop directories and process environment policy."""

from __future__ import annotations

from pathlib import Path

XDG_CONFIG_HOME = "XDG_CONFIG_HOME"
XDG_DATA_HOME = "XDG_DATA_HOME"
XDG_CACHE_HOME = "XDG_CACHE_HOME"
XDG_STATE_HOME = "XDG_STATE_HOME"
XDG_DIRECTORIES = {
    XDG_CONFIG_HOME: Path(".config"),
    XDG_DATA_HOME: Path(".local/share"),
    XDG_CACHE_HOME: Path(".cache"),
    XDG_STATE_HOME: Path(".local/state"),
}
SESSION_KEYS = frozenset({"XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"})
PACKAGE_KEYS = frozenset({"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL"})
