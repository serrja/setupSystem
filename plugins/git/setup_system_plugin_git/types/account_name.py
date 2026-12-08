from __future__ import annotations

from typing import Annotated

from pydantic import Field
from setup_system_plugin_git.types.account_pattern import ACCOUNT_PATTERN

AccountName = Annotated[str, Field(min_length=1, max_length=100, pattern=ACCOUNT_PATTERN)]
