from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import (
    Inputs,
)
from setup_system_plugin_git.types.account_name import AccountName


class KeyAccount(Inputs):
    host: str = Field(
        description="Choose the hosting service for this account operation.",
        default="github.com",
        min_length=1,
        max_length=253,
    )
    account: AccountName = Field(
        description="Select the account whose session or resources this action will inspect."
    )
