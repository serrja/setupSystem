from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Generate(Inputs):
    name: str = Field(
        pattern=r"^[a-z][a-z0-9_-]{0,47}$",
        title="Key name",
        description="A new private directory under ~/.ssh/setup-system contains the pair.",
    )
