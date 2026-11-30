"""Immutable plans, confirmed execution identities and evidence."""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Literal, Self
from uuid import UUID

from packaging.version import Version
from pydantic import Field, field_validator, model_validator

from setup_system_sdk.contracts.common import ActionId, Identifier, Inputs, Values
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.enums.operation import (
    CancellationPolicy,
    EventLevel,
    EventPhase,
    Outcome,
)
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.enums.resources import ResourceEffect as ResourceEffect
from setup_system_sdk.contracts.failures import FailureReport
from setup_system_sdk.contracts.resources import Resource

if TYPE_CHECKING:
    from setup_system_sdk.contracts.manifests import Manifest


class Executor(Inputs):
    plugin_id: Identifier
    version: str
    release_digest: Digest
    generation: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_-]+$")

    @field_validator("version")
    @classmethod
    def valid_version(cls, value: str) -> str:
        Version(value)
        return value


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
    executor: Executor
    handler: ActionId
    capability: ActionId | None = None
    contract_version: str
    payload: Values = Field(default_factory=dict)
    review: StepReview | None = None
    resources: tuple[Resource, ...] = Field(default=(), max_length=4096)
    permissions: frozenset[Permission] = frozenset()
    lock_keys: tuple[ActionId, ...] = Field(default=(), max_length=128)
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
    failure: FailureReport | None = Field(default=None, exclude_if=lambda value: value is None)
    recovery_digest: Digest | None = None
    events: tuple[ActionEvent, ...] = Field(default=(), max_length=64)
    recovery_id: str | None = Field(default=None, pattern=r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")
    outcome: Outcome
    message: str = Field(max_length=8192)
    resources: list[Resource] = Field(default_factory=list, max_length=4096)

    @classmethod
    def observed(cls, *, outcome: Outcome, message: str, resources: list[Resource]) -> Result:
        """Report a set of resources checked together by a native readback handler."""
        if outcome in (Outcome.COMPLETE, Outcome.CHANGED, Outcome.NO_CHANGES, Outcome.NEEDS_REBOOT):
            resources = [row.model_copy(update={"verified": True}) for row in resources]
        return cls(outcome=outcome, message=message, resources=resources)


class Snapshot(Inputs):
    revision: Literal[4] = 4
    operation_id: UUID
    executor: Executor
    action_id: ActionId
    settings_revision: str
    rollback_of: UUID | None = None
    overrides: Values = Field(default_factory=dict, repr=False)
    settings: Values = Field(repr=False)
    inputs: Values = Field(repr=False)
    plan: Plan
    dependencies: tuple[Identifier, ...] = ()
    holdings: tuple[Resource, ...] = ()

    def grants_terminal(self, executor: Executor, step: StepPlan, manifest: Manifest) -> bool:
        """Bind local terminal access to this confirmed action and executor."""
        return (
            self.rollback_of is None
            and step in self.plan.steps
            and self.executor == step.executor == executor
            and (manifest.id, manifest.version) == (executor.plugin_id, executor.version)
            and step.capability is None
            and step.handler == self.action_id
            and Permission.NATIVE_TERMINAL in step.permissions
            and any(
                a.id == self.action_id and Permission.NATIVE_TERMINAL in a.permissions
                for a in manifest.actions
            )
        )

    @model_validator(mode="after")
    def validate_execution(self) -> Self:
        if self.plan.resources and not self.plan.steps:
            raise ValueError("A confirmed resource requires a step owner")
        return self


class Receipt(Inputs):
    revision: Literal[4] = 4
    operation_id: UUID
    step_key: Identifier
    executor: Executor
    result: Result

    def validate_for(self, operation_id: UUID, step: StepPlan) -> None:
        if (self.operation_id, self.step_key, self.executor) != (
            operation_id,
            step.step_key,
            step.executor,
        ):
            raise ValueError("Receipt does not identify the confirmed step")
        expected = {(r.kind, r.identity): r for r in step.resources}
        seen: set[tuple[str, str]] = set()
        for resource in self.result.resources:
            key = resource.kind, resource.identity
            approved = expected.get(key)
            if approved is None or key in seen:
                raise ValueError("Receipt exceeds the approved resources")
            approved.validate_observation(resource)
            seen.add(key)
