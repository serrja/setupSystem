from __future__ import annotations

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_docker.enums import EngineMode


class Selection(Inputs):
    mode: EngineMode
    context: str
    host: str
    engine: str
