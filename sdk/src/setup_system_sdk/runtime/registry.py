"""Bind release metadata to action services at the worker composition root."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs, Values
from setup_system_sdk.contracts.enums.operation import ActionMode, CancellationPolicy, Outcome
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.enums.resources import ResourceEffect
from setup_system_sdk.contracts.enums.ui import StorageScope
from setup_system_sdk.contracts.forms import form_schema
from setup_system_sdk.contracts.manifests import Action, Capability
from setup_system_sdk.contracts.operations import Plan, Receipt, Result, StepPlan, StepReview
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.ports.provider import Provider
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.services import ActionServices

type PlanAction = Callable[[str, PluginSettings, Inputs, PluginContext | None], Awaitable[Plan]]
type ObserveAction = Callable[
    [Plan, PluginSettings, Inputs, PluginContext | None], Awaitable[Result]
]
type ExecuteAction = Callable[[str, PluginSettings, Inputs, Plan, PluginContext], Awaitable[Result]]
type ObserveStep = Callable[[StepPlan, Receipt | None, PluginContext], Awaitable[Result]]


@dataclass(frozen=True)
class CapabilityHandler:
    version: str
    handler: Provider
    permissions: frozenset[Permission] = frozenset()


@dataclass(frozen=True)
class ActionDefinition:
    metadata: Action
    schema: type[Inputs]
    planner: PlanAction
    observe: ObserveAction
    step_readback: ObserveStep | None = None
    executor: ExecuteAction | None = None

    async def plan(
        self, settings: PluginSettings, inputs: Inputs, context: PluginContext | None
    ) -> Plan:
        return await self.planner(self.metadata.id, settings, inputs, context)

    def validate(self, values: Values) -> Inputs:
        return self.schema.model_validate(values)

    async def verify(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        """Bind successful plugin readback to the exact set of confirmed resources."""
        result = await self.observe(plan, settings, inputs, context)
        complete = result.outcome in {
            Outcome.COMPLETE,
            Outcome.CHANGED,
            Outcome.NO_CHANGES,
            Outcome.NEEDS_REBOOT,
        }
        expected = {(r.kind, r.identity): r for r in plan.resources}
        observed = {(r.kind, r.identity): r for r in result.resources}
        if (
            len(expected) != len(plan.resources)
            or len(observed) != len(result.resources)
            or observed.keys() - expected.keys()
            or (complete and observed.keys() != expected.keys())
        ):
            return Result(
                outcome=Outcome.PARTIAL, message="Readback omitted or repeated a resource."
            )
        for key, row in observed.items():
            approved = expected[key]
            if not row.verified and complete:
                return Result(
                    outcome=Outcome.PARTIAL, message="The handler did not verify every resource."
                )
            if not row.verified:
                continue
            if (
                (
                    row.ownership,
                    row.effect,
                    row.cleanup,
                    row.consumers,
                    row.source_sha256,
                    row.before,
                    row.before_permissions,
                )
                != (
                    approved.ownership,
                    approved.effect,
                    approved.cleanup,
                    approved.consumers,
                    approved.source_sha256,
                    approved.before,
                    approved.before_permissions,
                )
                or (approved.after is not None and row.after != approved.after)
                or (approved.effect is ResourceEffect.REMOVE and row.after is not None)
                or (approved.remote_id is not None and row.remote_id != approved.remote_id)
                or (
                    approved.permissions is not None
                    and row.permissions != approved.permissions
                    and complete
                )
            ):
                return Result(
                    outcome=Outcome.PARTIAL, message="Readback differs from the confirmation."
                )
        return result

    async def bind_plan(
        self, settings: PluginSettings, inputs: Inputs, context: PluginContext
    ) -> Plan:
        plan = await self.plan(settings, inputs, context)
        if plan.steps or not context.action:
            return plan
        if context.action.mode in {ActionMode.READ_ONLY, ActionMode.MANUAL} or plan.outcome not in {
            Outcome.READY,
            Outcome.NO_CHANGES,
        }:
            return plan.model_copy(update={"resources": []})
        if not plan.resources and plan.outcome is Outcome.NO_CHANGES:
            return plan
        step = StepPlan(
            step_key=self.metadata.step_key,
            executor=context.executor,
            handler=self.metadata.id,
            contract_version=self.metadata.contract_version,
            permissions=frozenset(context.action.permissions),
            cancellation=CancellationPolicy.SAFE_BOUNDARY
            if {Permission.ROOT, Permission.SU, Permission.SUDO}.intersection(
                context.action.permissions
            )
            else CancellationPolicy.TERMINATE,
            payload={
                "settings": settings.model_dump(mode="json"),
                "inputs": inputs.model_dump(mode="json"),
            },
            review=StepReview.from_plan(plan),
            resources=tuple(plan.resources),
        )
        return plan.model_copy(update={"steps": (step,)})

    async def confirm(
        self, plan: Plan, settings: PluginSettings, inputs: Inputs, context: PluginContext
    ) -> Result:
        if self.metadata.delegate:
            if not plan.steps and plan.outcome is Outcome.NO_CHANGES:
                return Result(outcome=Outcome.NO_CHANGES, message=plan.summary)
            (step,) = plan.steps
            if step.capability != self.metadata.delegate:
                raise ValueError("Unexpected delegated step")
            request = CapabilityRequest(
                capability=step.capability,
                step_key=step.step_key,
                payload={
                    **step.payload,
                    "evidence": [r.model_dump(mode="json") for r in step.resources],
                },
            )
            return Result.model_validate((await context.inspect_provider(request))["result"])
        return await self.verify(plan, settings, inputs, context)


@dataclass(frozen=True)
class PluginDefinition:
    services: ActionServices
    settings_model: type[PluginSettings]
    actions: tuple[ActionDefinition, ...]
    capabilities: Mapping[str, CapabilityHandler]
    registry: Mapping[str, ActionDefinition] = field(init=False)

    def __post_init__(self) -> None:
        registered = {handler.metadata.id: handler for handler in self.actions}
        if len(registered) != len(self.actions):
            raise ValueError("An action has multiple handlers")
        for action in self.actions:
            if (
                action.metadata.mode in {ActionMode.MUTATION, ActionMode.AUTHENTICATED_CHECK}
                and not action.metadata.delegate
                and not {Permission.ROOT, Permission.SUDO, Permission.SU}.intersection(
                    action.metadata.permissions
                )
                and action.executor is None
            ):
                raise ValueError(f"Missing executor for {action.metadata.id}")
        object.__setattr__(self, "registry", MappingProxyType(registered))
        object.__setattr__(self, "capabilities", MappingProxyType(dict(self.capabilities)))

    def contract(self) -> Values:
        grants = {p for action in self.actions for p in action.metadata.permissions}
        grants.update(
            p for capability in self.capabilities.values() for p in capability.permissions
        )
        return {
            "permissions": [p.value for p in sorted(grants)],
            "actions": [a.metadata.model_dump(mode="json") for a in self.actions],
            "provides": [
                Capability(
                    id=key,
                    version=cap.version,
                    permissions=tuple(sorted(cap.permissions)),
                    request_schema=cap.handler.request_model.model_json_schema(),
                ).model_dump(mode="json")
                for key, cap in self.capabilities.items()
            ],
            "environment_fields": dict(self.settings_model.environment_fields),
            "settings_version": self.settings_model.schema_version,
            "settings_schema": form_schema(self.settings_model, StorageScope.SETTINGS),
            "input_schemas": {
                k: form_schema(a.schema, StorageScope.ACTION) for k, a in self.registry.items()
            },
        }

    def local_handler(self, step: StepPlan) -> "LocalHandler":
        action = self.registry[step.handler]
        if action.metadata.contract_version != step.contract_version or action.metadata.delegate:
            raise ValueError(
                f"Unregistered local step contract {step.handler}/{step.contract_version}"
            )
        return LocalHandler(action, self.settings_model)


@dataclass(frozen=True)
class LocalHandler:
    action: ActionDefinition
    settings_model: type[PluginSettings]

    def arguments(self, step: StepPlan) -> tuple[PluginSettings, Inputs, Plan]:
        params = LocalArguments.model_validate(step.payload)
        return (
            self.settings_model.model_validate(params.settings),
            self.action.validate(params.inputs),
            step.proposal(),
        )

    async def execute(self, step: StepPlan, context: PluginContext) -> Receipt:
        if context.native_call is not None:
            return await context.execute_native()
        settings, inputs, proposal = self.arguments(step)
        fresh = await self.action.plan(settings, inputs, context)
        if fresh != proposal:
            raise ValueError("The confirmed local precondition changed")
        if fresh.outcome is Outcome.NO_CHANGES:
            result = Result(
                outcome=Outcome.NO_CHANGES, message=fresh.summary, resources=fresh.resources
            )
        else:
            if self.action.executor is None:
                raise ValueError(f"Missing execution grant or handler for {step.handler}")
            result = await self.action.executor(step.handler, settings, inputs, proposal, context)
        return Receipt(
            operation_id=context.operation_id,
            step_key=step.step_key,
            executor=context.executor,
            result=result,
        )

    async def readback(
        self, step: StepPlan, receipt: Receipt | None, context: PluginContext
    ) -> Result:
        if self.action.step_readback:
            return await self.action.step_readback(step, receipt, context)
        settings, inputs, proposal = self.arguments(step)
        return await self.action.verify(proposal, settings, inputs, context)


class LocalArguments(Inputs):
    settings: Values
    inputs: Values
