from __future__ import annotations

from pydantic import Field

from setup_system_plugin_git.models.key_account import KeyAccount


class Revoke(KeyAccount):
    key_id: int = Field(
        description="Select the remote public key by its server-issued identifier.",
        gt=0,
        title="Remote key ID",
    )
