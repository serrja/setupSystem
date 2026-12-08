from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator

from setup_system_plugin_git.models.named_identity import NamedIdentity


class Identity(NamedIdentity):
    directory: Path = Field(
        title="Repository directory",
        description="Apply this identity to repositories under this existing directory.",
        json_schema_extra={"ui": {"widget": "path"}},
    )
    name: Annotated[str, Field(min_length=1, max_length=128, title="Commit author")] = Field(
        description="Set the author name recorded in new Git commits."
    )
    email: str = Field(
        description="Use this email address as the author address for commits.",
        max_length=254,
        pattern=r"^[^@\s<>]+@[^@\s<>]+$",
        title="Commit email",
    )
    editor: Literal["nvim", "vim", "nano"] = Field(
        description="Open commit messages with the selected editor.",
        default="nvim",
        title="Commit editor",
    )
    signing_key: str = Field(
        default="",
        pattern="^([0-9A-Fa-f]{40}|[0-9A-Fa-f]{64})?$",
        description="Full OpenPGP fingerprint. Leave empty for unsigned commits.",
    )

    @field_validator("name", "email")
    @classmethod
    def printable_identity(cls, value: str) -> str:
        if not value.strip() or not value.isprintable():
            raise ValueError("Enter a printable single-line identity")
        return value
