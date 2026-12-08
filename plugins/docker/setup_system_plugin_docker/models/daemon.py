from __future__ import annotations

from typing import Literal

from pydantic import Field

from setup_system.sdk.plugins import (
    Inputs,
)


class Daemon(Inputs):
    driver: Literal["local", "json-file"] = Field(
        description="Choose the supported log driver for this Docker configuration.",
        default="local",
        title="Container log driver",
    )
    log_size_mib: int = Field(
        description="Limit the size of an individual container log file in MiB.",
        default=10,
        ge=1,
        le=1024,
        title="Maximum log file size",
        json_schema_extra={"ui": {"units": "MiB"}},
    )
    log_files: int = Field(
        description="Set the maximum number of rotated log files kept per container.",
        default=3,
        ge=1,
        le=64,
        title="Number of rotated log files",
    )
