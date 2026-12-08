from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_debian.models.__device import _Device


class _BlockDevices(BaseModel):
    blockdevices: tuple[_Device, ...] = Field(min_length=1)
