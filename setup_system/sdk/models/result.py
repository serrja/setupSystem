from __future__ import annotations

from pydantic import Field

from setup_system.sdk.enums import Outcome
from setup_system.sdk.models.action_event import ActionEvent
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.models.resource import Resource


class Result(Inputs):
    failure: ErrorReport | None = Field(default=None, exclude_if=lambda value: value is None)
    events: tuple[ActionEvent, ...] = Field(default=(), max_length=64)
    outcome: Outcome
    message: str = Field(max_length=8192)
    resources: list[Resource] = Field(default_factory=list, max_length=4096)

    @classmethod
    def observed(cls, *, outcome: Outcome, message: str, resources: list[Resource]) -> Result:
        """Report a set of resources checked together by a native readback handler."""
        if outcome in (Outcome.COMPLETE, Outcome.CHANGED, Outcome.NO_CHANGES, Outcome.NEEDS_REBOOT):
            resources = [row.model_copy(update={"verified": True}) for row in resources]
        return cls(outcome=outcome, message=message, resources=resources)
