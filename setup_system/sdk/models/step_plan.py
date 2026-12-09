from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import Field

from setup_system.sdk._validation import ActionId, Identifier, Values
from setup_system.sdk.enums import CancellationPolicy
from setup_system.sdk.enums.permission import Permission
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.models.resource import Resource

if TYPE_CHECKING:
    from setup_system.sdk.models.plan import Plan

from setup_system.sdk.models.step_review import StepReview


class StepPlan(Inputs):
    step_key: Identifier
    plugin_id: Identifier
    handler: ActionId
    capability: ActionId | None = None
    payload: Values = Field(default_factory=dict)
    review: StepReview | None = None
    resources: tuple[Resource, ...] = Field(default=(), max_length=4096)
    permissions: frozenset[Permission] = frozenset()
    cancellation: CancellationPolicy = CancellationPolicy.TERMINATE

    def proposal(self) -> Plan:
        from setup_system.sdk.models.plan import Plan

        if self.review is None:
            raise ValueError("The step has no registered review")
        return Plan(
            summary=self.review.summary,
            warnings=list(self.review.warnings),
            outcome=self.review.outcome,
            resources=list(self.resources),
        )
