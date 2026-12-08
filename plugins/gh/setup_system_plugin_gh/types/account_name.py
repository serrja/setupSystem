from __future__ import annotations

from typing import Annotated

from pydantic import Field
from setup_system_plugin_gh.types.name import NAME

AccountName = Annotated[str, Field(min_length=1, max_length=100, pattern=NAME.pattern)]
