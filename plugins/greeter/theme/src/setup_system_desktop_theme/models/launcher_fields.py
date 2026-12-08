from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class LauncherFields(BaseModel):
    profile_id: str = Field(
        pattern=r"^[a-z][a-z0-9_-]{0,47}$",
        title="Launcher profile ID",
        description="Stable identifier used in the desktop entry filename.",
    )
    name: str = Field(
        min_length=1,
        max_length=80,
        title="Application menu label",
        description="Display name shown by the desktop application menu.",
    )

    @field_validator("name")
    @classmethod
    def menu_label(cls, value: str) -> str:
        if not value.isprintable() or value.strip() != value or "\\" in value:
            raise ValueError(
                "Enter a single-line menu label without surrounding whitespace or escapes"
            )
        return value
