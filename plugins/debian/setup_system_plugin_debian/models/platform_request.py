from __future__ import annotations

from typing import Literal

from setup_system.sdk.plugins import Inputs


class PlatformRequest(Inputs):
    detail: Literal["target", "session", "observations"] = "target"
