from __future__ import annotations

from pydantic import Field, field_validator

from setup_system_plugin_git.models.public_key import PublicKey


class Upload(PublicKey):
    title: str = Field(
        description="Enter a recognizable display label for the selected record.",
        min_length=1,
        max_length=80,
    )

    @field_validator("title")
    @classmethod
    def plain_title(cls, value: str) -> str:
        if not value.strip() or not value.isprintable():
            raise ValueError("Enter a printable key title")
        return value
