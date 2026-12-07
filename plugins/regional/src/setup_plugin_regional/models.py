"""Regional settings and their reviewed inputs."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from setup_system.sdk.plugins import Inputs

RegionalKind = Literal["timezone", "locale", "keyboard"]


class Timezone(Inputs):
    value: str = Field(
        description="Use the selected native value for this operation.",
        title="Timezone",
        max_length=128,
        pattern=r"^[A-Za-z0-9/_.+-]+$",
        json_schema_extra={"ui": {"widget": "select", "choice_provider": "timezone"}},
    )


class Locale(Inputs):
    value: str = Field(
        description="Use the selected native value for this operation.",
        title="UTF-8 locale",
        max_length=32,
        pattern=r"^(C|[a-z]{2,3}_[A-Z]{2})\.UTF-8$",
        json_schema_extra={"ui": {"widget": "select", "choice_provider": "locale"}},
    )


class Keyboard(Inputs):
    layouts: list[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,15}$")]] = Field(
        title="Keyboard layouts in order",
        description="The first selected layout is the default.",
        min_length=1,
        max_length=4,
        json_schema_extra={"ui": {"widget": "selection_list", "choice_provider": "keyboard"}},
    )


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    setting: RegionalKind
    value: str
    before: str | None
    boot: str
