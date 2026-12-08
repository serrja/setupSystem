from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_git.models.revoke import Revoke


class CleanupKeys(Inputs):
    keys: list[Revoke] = Field(
        min_length=1, max_length=32, description="Select exact keys by host, account and ID."
    )
