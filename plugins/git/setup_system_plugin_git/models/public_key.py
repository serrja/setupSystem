from __future__ import annotations

from pathlib import Path

from pydantic import Field

from setup_system_plugin_git.models.key_account import KeyAccount


class PublicKey(KeyAccount):
    public_key: Path = Field(
        description="Choose the OpenSSH public key file to associate with the remote account.",
        title="OpenSSH public key",
        json_schema_extra={"ui": {"widget": "path"}},
    )
