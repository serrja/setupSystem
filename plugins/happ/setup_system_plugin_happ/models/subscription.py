from __future__ import annotations

from typing import Literal, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_happ.types.slug import Slug


class Subscription(Inputs):
    subscription: Slug = Field(
        description="Identify the local subscription whose settings or routes this action uses.",
        title="Local subscription ID",
    )
    title: str = Field(
        description="Enter a recognizable display label for the selected record.",
        min_length=1,
        max_length=80,
        title="Display name",
    )
    source_type: Literal["standard", "provider-json"] = Field(
        description="Select the subscription format provided by the VPN service.",
        default="standard",
        title="Source format",
    )
    url_handling: Literal["system-keyring", "enter-in-happ"] = Field(
        default="system-keyring",
        title="Subscription URL handling",
        description="Choose the system keyring or enter the URL directly in Happ at each import.",
    )
    url_reference: UUID | None = Field(
        default=None,
        title="Subscription URL",
        description="Store the HTTPS URL in the system keyring.",
        json_schema_extra={
            "ui": {
                "widget": "secret_reference",
                "secret": True,
                "visible_when": {"url_handling": "system-keyring"},
            }
        },
    )

    @model_validator(mode="after")
    def selected_storage(self) -> Self:
        if (self.url_reference is not None) != (self.url_handling == "system-keyring"):
            raise ValueError("Choose a keyring reference only for system-keyring handling")
        return self

    @field_validator("title")
    @classmethod
    def printable_title(cls, value: str) -> str:
        if not value.strip() or not value.isprintable() or "://" in value:
            raise ValueError("Enter a plain display name")
        return value
