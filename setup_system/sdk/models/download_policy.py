"""Transfer budget and explicit trust inputs for the download port."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from setup_system.sdk._validation import Inputs
from setup_system.sdk.configuration.defaults import DOWNLOAD_TOTAL_TIMEOUT
from setup_system.sdk.types import PositiveFloatValue, PositiveIntValue

Hostname = Annotated[str, Field(pattern=r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")]


class DownloadPolicy(Inputs):
    allowed_hosts: frozenset[Hostname] = Field(min_length=1)
    max_bytes: PositiveIntValue
    timeout: PositiveFloatValue
    total_timeout: PositiveFloatValue = DOWNLOAD_TOTAL_TIMEOUT
    follow_redirects: bool = True
