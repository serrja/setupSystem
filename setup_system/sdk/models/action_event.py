from __future__ import annotations

from typing import Literal

from pydantic import Field

from setup_system.sdk._validation import Identifier, Inputs
from setup_system.sdk.enums import EventLevel, EventPhase, Outcome


class ActionEvent(Inputs):
    """A worker observation. The host binds its operation, action and plugin identity."""

    level: EventLevel = EventLevel.INFO
    phase: EventPhase
    message_code: Identifier
    outcome: Outcome | None = None
    details: dict[Literal["resource_count"], int] = Field(default_factory=dict)
