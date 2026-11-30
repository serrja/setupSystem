"""Method-specific contracts for the worker's bounded exchange."""

from typing import Annotated, Literal, cast
from uuid import UUID

from pydantic import Field, TypeAdapter

from setup_system_sdk.contracts.common import ActionId, Identifier, Inputs, Values
from setup_system_sdk.contracts.enums.operation import WorkerMethod
from setup_system_sdk.contracts.failures import FailureReport
from setup_system_sdk.contracts.operations import (
    Executor,
    Plan,
    Receipt,
    Result,
    Snapshot,
    StepPlan,
)
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.contracts.resources import Resource

LIMIT = 512 * 1024


class ReplyBody(Inputs):
    method: WorkerMethod


class InspectReply(ReplyBody):
    method: Literal[WorkerMethod.INSPECT] = WorkerMethod.INSPECT
    result: Result


class ValidateReply(ReplyBody):
    method: Literal[WorkerMethod.VALIDATE] = WorkerMethod.VALIDATE
    settings: Values


class ChoicesReply(ReplyBody):
    method: Literal[WorkerMethod.CHOICES] = WorkerMethod.CHOICES
    choices: tuple[str, ...] = Field(max_length=128)


class PlanReply(ReplyBody):
    method: Literal[WorkerMethod.PLAN] = WorkerMethod.PLAN
    plan: Plan
    settings: Values


class VerifyReply(ReplyBody):
    method: Literal[WorkerMethod.VERIFY] = WorkerMethod.VERIFY
    result: Result


class UpgradeSettingsReply(ReplyBody):
    method: Literal[WorkerMethod.UPGRADE_SETTINGS] = WorkerMethod.UPGRADE_SETTINGS
    settings: Values


class RestorePlanReply(ReplyBody):
    method: Literal[WorkerMethod.RESTORE_PLAN] = WorkerMethod.RESTORE_PLAN
    step: StepPlan


class ExecuteReply(ReplyBody):
    method: Literal[WorkerMethod.EXECUTE] = WorkerMethod.EXECUTE
    receipt: Receipt


class ReadbackReply(ReplyBody):
    method: Literal[WorkerMethod.READBACK] = WorkerMethod.READBACK
    result: Result


class InspectCapabilityReply(ReplyBody):
    method: Literal[WorkerMethod.PROVIDER_INSPECT] = WorkerMethod.PROVIDER_INSPECT
    facts: Values


class PlanCapabilityReply(ReplyBody):
    method: Literal[WorkerMethod.PROVIDER_PLAN] = WorkerMethod.PROVIDER_PLAN
    step: StepPlan


class FailureReply(Inputs):
    method: Literal["failure"] = "failure"
    error: FailureReport


type Reply = Annotated[
    InspectReply
    | ValidateReply
    | ChoicesReply
    | PlanReply
    | VerifyReply
    | RestorePlanReply
    | UpgradeSettingsReply
    | ExecuteReply
    | ReadbackReply
    | InspectCapabilityReply
    | PlanCapabilityReply
    | FailureReply,
    Field(discriminator="method"),
]


class RequestBody[R: ReplyBody](Inputs):
    operation_id: UUID | None = None
    plugin_id: Identifier
    executor: Executor | None = None
    method: WorkerMethod

    def response(self, reply: Reply) -> R:
        if isinstance(reply, FailureReply) or reply.method != self.method:
            raise ValueError(f"Expected {self.method.value} reply, received {reply.method}")
        return cast(R, reply)


class SettingsRequest[R: ReplyBody](RequestBody[R]):
    holdings: tuple[Resource, ...] = ()
    saved: Values = Field(default_factory=dict, repr=False)
    overrides: Values = Field(default_factory=dict, repr=False)


class ActionRequest[R: ReplyBody](SettingsRequest[R]):
    action_id: ActionId
    inputs: Values = Field(default_factory=dict, repr=False)


class CapabilityMethod[R: ReplyBody](RequestBody[R]):
    holdings: tuple[Resource, ...] = ()
    capability_request: CapabilityRequest


class StepRequest[R: ReplyBody](RequestBody[R]):
    operation_id: UUID
    snapshot: Snapshot
    step_key: Identifier

    def confirmed_step(self) -> StepPlan:
        if self.snapshot.operation_id != self.operation_id:
            raise ValueError("Snapshot belongs to a different operation")
        for step in self.snapshot.plan.steps:
            if step.step_key == self.step_key and step.executor == self.executor:
                return step
        raise ValueError("Unknown confirmed step or executor")


class InspectRequest(SettingsRequest[InspectReply]):
    method: Literal[WorkerMethod.INSPECT] = WorkerMethod.INSPECT


class ValidateRequest(SettingsRequest[ValidateReply]):
    method: Literal[WorkerMethod.VALIDATE] = WorkerMethod.VALIDATE


class ChoicesRequest(SettingsRequest[ChoicesReply]):
    method: Literal[WorkerMethod.CHOICES] = WorkerMethod.CHOICES
    provider: Identifier
    query: str = Field(default="", max_length=256)


class PlanRequest(ActionRequest[PlanReply]):
    method: Literal[WorkerMethod.PLAN] = WorkerMethod.PLAN


class VerifyRequest(ActionRequest[VerifyReply]):
    method: Literal[WorkerMethod.VERIFY] = WorkerMethod.VERIFY
    plan: Plan


class UpgradeSettingsRequest(RequestBody[UpgradeSettingsReply]):
    method: Literal[WorkerMethod.UPGRADE_SETTINGS] = WorkerMethod.UPGRADE_SETTINGS
    source_version: int = Field(ge=1)
    saved: Values


class RestorePlanRequest(StepRequest[RestorePlanReply]):
    method: Literal[WorkerMethod.RESTORE_PLAN] = WorkerMethod.RESTORE_PLAN
    receipt: Receipt


class ExecuteRequest(StepRequest[ExecuteReply]):
    method: Literal[WorkerMethod.EXECUTE] = WorkerMethod.EXECUTE
    action_id: ActionId


class ReadbackRequest(StepRequest[ReadbackReply]):
    method: Literal[WorkerMethod.READBACK] = WorkerMethod.READBACK
    receipt: Receipt | None = None


class InspectCapabilityRequest(CapabilityMethod[InspectCapabilityReply]):
    method: Literal[WorkerMethod.PROVIDER_INSPECT] = WorkerMethod.PROVIDER_INSPECT


class PlanCapabilityRequest(CapabilityMethod[PlanCapabilityReply]):
    method: Literal[WorkerMethod.PROVIDER_PLAN] = WorkerMethod.PROVIDER_PLAN


type Request = Annotated[
    InspectRequest
    | ValidateRequest
    | ChoicesRequest
    | PlanRequest
    | VerifyRequest
    | RestorePlanRequest
    | UpgradeSettingsRequest
    | ExecuteRequest
    | ReadbackRequest
    | InspectCapabilityRequest
    | PlanCapabilityRequest,
    Field(discriminator="method"),
]
REQUESTS = TypeAdapter(Request)


def requested_action(request: Request) -> str | None:
    if isinstance(request, (ActionRequest, ExecuteRequest)):
        return request.action_id
    if isinstance(request, StepRequest):
        return request.snapshot.action_id
    return None


def requested_holdings(request: Request) -> tuple[Resource, ...]:
    if isinstance(request, (SettingsRequest, CapabilityMethod)):
        return request.holdings
    if isinstance(request, StepRequest):
        return request.snapshot.holdings
    return ()
