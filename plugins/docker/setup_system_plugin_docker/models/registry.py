from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Registry(Inputs):
    host: str = Field(
        description="Choose the endpoint for this local Docker context.",
        default="docker.io",
        max_length=253,
        pattern=r"^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z0-9-]+(:[0-9]{1,5})?$",
    )
