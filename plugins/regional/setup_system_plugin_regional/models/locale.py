from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Locale(Inputs):
    value: str = Field(
        description="Use the selected native value for this operation.",
        title="UTF-8 locale",
        max_length=32,
        pattern=r"^(C|[a-z]{2,3}_[A-Z]{2})\.UTF-8$",
        json_schema_extra={"ui": {"widget": "select", "choice_provider": "locale"}},
    )
