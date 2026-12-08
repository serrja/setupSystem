from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class RetiredPackage(Inputs):
    name: str = Field(
        pattern=r"^[a-z0-9][a-z0-9+.-]+$",
        max_length=128,
        title="Formerly managed package",
        description="Choose one package removed from this plugin's install list.",
        json_schema_extra={"ui": {"choice_provider": "retired-packages"}},
    )
