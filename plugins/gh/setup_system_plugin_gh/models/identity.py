from __future__ import annotations

from pydantic import BaseModel

from setup_system_plugin_gh.types.account_name import AccountName


class Identity(BaseModel):
    login: AccountName
