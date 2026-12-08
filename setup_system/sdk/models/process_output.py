from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from setup_system.sdk.enums.process_channel import ProcessChannel


class ProcessOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    channel: ProcessChannel
    chunk: Annotated[bytes, Field(min_length=1, repr=False)]
