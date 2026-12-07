"""Review and result data for the current action."""

from __future__ import annotations

import hashlib
import json
from typing import Literal, Self

from pydantic import Field, model_validator

from setup_system.sdk._permissions import Permission
from setup_system.sdk._validation import ActionId, Identifier, Inputs, Values
from setup_system.sdk.diagnostics import ErrorView
from setup_system.sdk.plugins.outcomes import (
    CancellationPolicy,
    EventLevel,
    EventPhase,
    Outcome,
)
from setup_system.sdk.plugins.resources import Resource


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
        if self.review is None:
            raise ValueError("The step has no registered review")
        return Plan(
            summary=self.review.summary,
            warnings=list(self.review.warnings),
            outcome=self.review.outcome,
            resources=list(self.resources),
        )


class Plan(Inputs):
    steps: tuple[StepPlan, ...] = Field(default=(), max_length=256)

    summary: str = Field(max_length=8192)
    resources: list[Resource] = Field(default_factory=list, max_length=4096)
    warnings: list[str] = Field(default_factory=list, max_length=64)
    outcome: Outcome = Outcome.READY

    @model_validator(mode="after")
    def validate_steps(self) -> Self:
        if len({s.step_key for s in self.steps}) != len(self.steps):
            raise ValueError("Step keys must be unique")
        keys = [(r.kind, r.identity) for r in self.resources]
        if len(keys) != len(set(keys)):
            raise ValueError("A plan repeats a resource")
        if self.steps:
            rows = [r for step in self.steps for r in step.resources]
            if len(rows) != len(keys) or {(r.kind, r.identity): r for r in rows} != dict(
                zip(keys, self.resources, strict=True)
            ):
                raise ValueError("Step resources must partition the approved plan")
        return self

    def resource(self, kind: str, identity: str | None = None) -> Resource:
        """Require exactly one reviewed resource matching the handler's contract."""
        rows = [
            row
            for row in self.resources
            if row.kind == kind and (identity is None or row.identity == identity)
        ]
        if len(rows) != 1:
            raise ValueError(f"Expected one reviewed {kind} resource, found {len(rows)}")
        return rows[0]

    def digest(self) -> str:
        values = self.model_dump(mode="json")
        for step in values["steps"]:
            step["permissions"].sort()
        encoded = json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(encoded.encode()).hexdigest()


class ActionEvent(Inputs):
    """A worker observation. The host binds its operation, action and plugin identity."""

    level: EventLevel = EventLevel.INFO
    phase: EventPhase
    message_code: Identifier
    outcome: Outcome | None = None
    details: dict[Literal["resource_count"], int] = Field(default_factory=dict)


class Result(Inputs):
    failure: ErrorView | None = Field(default=None, exclude_if=lambda value: value is None)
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
