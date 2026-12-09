from __future__ import annotations

import hashlib
from typing import Self

from pydantic import Field, JsonValue, TypeAdapter, model_validator

from setup_system.sdk.enums import Outcome
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.models.resource import Resource
from setup_system.sdk.models.step_plan import StepPlan

_json = TypeAdapter[JsonValue](JsonValue)


def _ordered(value: JsonValue) -> JsonValue:
    if isinstance(value, dict):
        return {key: _ordered(item) for key, item in sorted(value.items())}
    if isinstance(value, list):
        return [_ordered(item) for item in value]
    return value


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
        encoded = _json.dump_json(_ordered(_json.validate_python(values)))
        return hashlib.sha256(encoded).hexdigest()
