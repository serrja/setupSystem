from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class NamedIdentity(Inputs):
    identity: str = Field(
        description="Name the local Git author identity used for this repository selection.",
        min_length=1,
        max_length=64,
        pattern="^[a-z][a-z0-9_-]*$",
        title="Identity name",
    )
