from __future__ import annotations

from typing import Annotated

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Keyboard(Inputs):
    layouts: list[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,15}$")]] = Field(
        title="Keyboard layouts in order",
        description="The first selected layout is the default.",
        min_length=1,
        max_length=4,
        json_schema_extra={"ui": {"widget": "selection_list", "choice_provider": "keyboard"}},
    )
