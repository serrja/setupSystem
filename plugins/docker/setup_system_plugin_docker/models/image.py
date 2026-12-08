from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Image(Inputs):
    digest: str = Field(
        description="Select an unused local image by its content digest.",
        pattern=r"^sha256:[a-f0-9]{64}$",
        title="Unused image digest",
        json_schema_extra={"ui": {"choice_provider": "unused_images"}},
    )
