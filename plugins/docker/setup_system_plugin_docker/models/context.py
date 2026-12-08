from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Context(Inputs):
    name: str = Field(
        description="Identify the Docker context whose configuration this action uses.",
        min_length=1,
        max_length=64,
        pattern="^[a-z][a-z0-9_-]*$",
        title="New context name",
    )
