from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_debian.models.__mount import _Mount


class _FindMount(BaseModel):
    filesystems: tuple[_Mount] = Field(min_length=1, max_length=1)
