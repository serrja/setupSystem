from __future__ import annotations

from pydantic import Field

from setup_system_plugin_git.models.public_key import PublicKey


class Probe(PublicKey):
    login: str = Field(
        description="Enter the SSH account login shown by the hosting service.",
        default="git",
        title="SSH transport user",
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$",
    )
