from __future__ import annotations

from typing import TYPE_CHECKING, Self

from pydantic import Field

from setup_system.sdk.enums import Outcome
from setup_system.sdk.models.inputs import Inputs

if TYPE_CHECKING:
    from setup_system.sdk.models.plan import Plan


class StepReview(Inputs):
    """Approved presentation and outcome; the step owns its resource observations."""

    summary: str = Field(max_length=8192)
    warnings: tuple[str, ...] = Field(max_length=64)
    outcome: Outcome

    @classmethod
    def from_plan(cls, plan: Plan) -> Self:
        if plan.steps:
            raise ValueError("A step review cannot contain other steps")
        return cls(summary=plan.summary, warnings=tuple(plan.warnings), outcome=plan.outcome)
