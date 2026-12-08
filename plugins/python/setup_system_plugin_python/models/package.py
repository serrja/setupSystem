from __future__ import annotations

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_python.models.index_wheel import IndexWheel


class Package(Inputs):
    name: str
    version: str
    marker: str | None = None
    wheels: list[IndexWheel]
