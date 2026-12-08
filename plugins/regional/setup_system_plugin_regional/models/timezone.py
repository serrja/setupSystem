from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Timezone(Inputs):
    value: str = Field(
        description="Use the selected native value for this operation.",
        title="Timezone",
        max_length=128,
        pattern=r"^[A-Za-z0-9/_.+-]+$",
        json_schema_extra={"ui": {"widget": "select", "choice_provider": "timezone"}},
    )
