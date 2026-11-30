"""Dispatch decoded worker messages to the methods of one selected definition."""

from dataclasses import replace
from functools import singledispatchmethod
from typing import Protocol

from pydantic import ValidationError

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts import transport as wire
from setup_system_sdk.contracts.common import Inputs, Values
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.file_changes import FileRollback
from setup_system_sdk.contracts.manifests import Manifest, UIHints
from setup_system_sdk.contracts.operations import Receipt, Result, StepPlan
from setup_system_sdk.operations.files.rollback import FileRollbackHandler
from setup_system_sdk.ports.provider import Provider
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition


class ContractError(Exception):
    def __init__(self, code: ErrorCode, message: str, field: tuple[str | int, ...] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field


def invalid_field(error: ValidationError, schema: Values) -> ContractError:
    detail = error.errors(include_url=False, include_input=False, include_context=False)[0]
    names: set[str] = set()

    def collect(node: Values) -> None:
        properties = node.get("properties")
        if isinstance(properties, dict):
            names.update(properties)
        for value in node.values():
            if isinstance(value, dict):
                collect(value)

    collect(schema)
    field = tuple(k for k in detail["loc"] if isinstance(k, int) or k in names)
    messages = {
        "missing": "Enter a value for the required field.",
        "extra_forbidden": "Remove the unrecognized field.",
        "literal_error": "Select a value from the available choices.",
        "enum": "Select a value from the available choices.",
    }
    return ContractError(
        ErrorCode.INVALID_INPUT,
        messages.get(detail["type"], "Check the value against the field requirements."),
        field,
    )


async def check_choices(
    backend: PluginDefinition,
    settings: PluginSettings,
    model: Inputs | PluginSettings,
    context: PluginContext,
    path: tuple[str | int, ...] = (),
) -> None:
    for name, descriptor in type(model).model_fields.items():
        extra = descriptor.json_schema_extra
        metadata = extra.get("ui") if isinstance(extra, dict) else None
        hints = UIHints.model_validate(metadata) if metadata else None
        value = getattr(model, name)
        values = enumerate(value) if isinstance(value, (tuple, list)) else [(None, value)]
        for index, item in values:
            field = (*path, name) if index is None else (*path, name, index)
            if isinstance(item, (Inputs, PluginSettings)):
                await check_choices(backend, settings, item, context, field)
            if item is None or not hints or not hints.choice_provider or hints.allow_custom:
                continue
            if (
                item
                not in (
                    await backend.services.choices(
                        hints.choice_provider, str(item), settings, context
                    )
                )[:128]
            ):
                raise ContractError(
                    ErrorCode.UNAVAILABLE_CHOICE, "Select an available choice.", field
                )


class StepHandler(Protocol):
    async def execute(self, step: StepPlan, context: PluginContext) -> Receipt: ...
    async def readback(
        self, step: StepPlan, receipt: Receipt | None, context: PluginContext
    ) -> Result: ...


class WorkerSession:
    def __init__(
        self, definition: PluginDefinition, manifest: Manifest, context: PluginContext
    ) -> None:
        self.definition = definition
        self.manifest = manifest
        self.context = context
        files = FileRollbackHandler()
        self.recovery = (
            {files.contract.handler_id: files}
            if any(a.supports_rollback for a in manifest.actions)
            else {}
        )

    def settings(self, request: wire.SettingsRequest[wire.ReplyBody]) -> PluginSettings:
        try:
            return self.definition.settings_model.resolve(
                saved=request.saved, overrides=request.overrides
            )
        except ValidationError as exc:
            raise invalid_field(exc, self.manifest.settings_schema) from exc

    def action(
        self, request: wire.ActionRequest[wire.ReplyBody]
    ) -> tuple[ActionDefinition, PluginSettings, Inputs, PluginContext]:
        action = self.definition.registry.get(request.action_id)
        if action is None:
            raise ContractError(ErrorCode.UNKNOWN_ACTION, f"Unknown action: {request.action_id}")
        try:
            inputs = action.validate(request.inputs)
        except ValidationError as exc:
            raise invalid_field(exc, self.manifest.input_schemas[action.metadata.id]) from exc
        return action, self.settings(request), inputs, replace(self.context, action=action.metadata)

    def provider(self, request: wire.CapabilityMethod[wire.ReplyBody]) -> Provider:
        call = request.capability_request
        binding = self.definition.capabilities.get(call.capability)
        if binding is None:
            raise ValueError(f"Unknown capability: {call.capability}")
        binding.handler.request_model.model_validate(call.payload)
        return binding.handler

    def handler(
        self, request: wire.ExecuteRequest | wire.ReadbackRequest
    ) -> tuple[StepPlan, StepHandler, PluginContext]:
        step = request.confirmed_step()
        context = self.context
        if request.snapshot.rollback_of:
            rollback = self.recovery.get(step.handler)
            if (
                not rollback
                or rollback.contract.contract_version != step.contract_version
                or step.capability
                or request.snapshot.action_id != rollback.contract.handler_id
                or request.snapshot.executor != step.executor
            ):
                raise ValueError("Unregistered recovery contract or executor")
            payload = FileRollback.model_validate(step.payload)
            if payload.source_operation_id != request.snapshot.rollback_of:
                raise ValueError("Recovery payload differs from the approved source operation")
            return step, rollback, replace(context, provider_call=None)
        if step.capability:
            cap = self.definition.capabilities[step.capability]
            if cap.version != step.contract_version:
                raise ValueError("Capability version differs from the approved step")
            cap.handler.request_model.model_validate(step.payload)
            return step, cap.handler, replace(context, provider_call=None)
        if step.executor != request.snapshot.executor:
            raise ValueError("The local step belongs to a different executor")
        action = self.definition.registry[step.handler]
        return step, self.definition.local_handler(step), replace(context, action=action.metadata)

    @singledispatchmethod
    async def invoke(self, request: wire.Request) -> wire.Reply:
        raise ContractError(
            ErrorCode.INVALID_REQUEST, f"Unregistered worker method: {request.method}"
        )

    @invoke.register
    async def plan(self, request: wire.PlanRequest) -> wire.PlanReply:
        action, settings, inputs, context = self.action(request)
        await check_choices(self.definition, settings, settings, context)
        await check_choices(self.definition, settings, inputs, context)
        return wire.PlanReply(
            plan=await action.bind_plan(settings, inputs, context),
            settings=settings.model_dump(mode="json"),
        )

    @invoke.register
    async def verify(self, request: wire.VerifyRequest) -> wire.VerifyReply:
        action, settings, inputs, context = self.action(request)
        return wire.VerifyReply(
            result=await action.confirm(request.plan, settings, inputs, context)
        )

    @invoke.register
    async def inspect(self, request: wire.InspectRequest) -> wire.InspectReply:
        return wire.InspectReply(
            result=await self.definition.services.inspect(self.settings(request), self.context)
        )

    @invoke.register
    async def validate(self, request: wire.ValidateRequest) -> wire.ValidateReply:
        settings = self.settings(request)
        await check_choices(self.definition, settings, settings, self.context)
        return wire.ValidateReply(settings=settings.model_dump(mode="json"))

    @invoke.register
    async def choices(self, request: wire.ChoicesRequest) -> wire.ChoicesReply:
        options = await self.definition.services.choices(
            request.provider, request.query, self.settings(request), self.context
        )
        return wire.ChoicesReply(choices=tuple(item for item in options[:128] if len(item) <= 512))

    @invoke.register
    async def inspect_capability(
        self, request: wire.InspectCapabilityRequest
    ) -> wire.InspectCapabilityReply:
        facts = await self.provider(request).inspect(
            request.capability_request, replace(self.context, provider_call=None)
        )
        return wire.InspectCapabilityReply(facts=facts)

    @invoke.register
    async def plan_capability(
        self, request: wire.PlanCapabilityRequest
    ) -> wire.PlanCapabilityReply:
        step = await self.provider(request).plan(
            request.capability_request, replace(self.context, provider_call=None)
        )
        grant = self.definition.capabilities[request.capability_request.capability]
        if step.permissions - grant.permissions:
            raise ValueError("Provider step exceeds the registered capability permissions")
        return wire.PlanCapabilityReply(step=step)

    @invoke.register
    async def restore_plan(self, request: wire.RestorePlanRequest) -> wire.RestorePlanReply:
        original = request.confirmed_step()
        action = self.definition.registry.get(request.snapshot.action_id)
        if (
            not action
            or not action.metadata.supports_rollback
            or request.snapshot.executor != original.executor
        ):
            raise ValueError("No rollback registered for the approved action and executor")
        request.receipt.validate_for(request.operation_id, original)
        recovery = self.recovery[FileRollback.handler_id]
        return wire.RestorePlanReply(step=await recovery.plan(original, request.receipt))

    @invoke.register
    async def execute(self, request: wire.ExecuteRequest) -> wire.ExecuteReply:
        step, handler, context = self.handler(request)
        receipt = await handler.execute(step, context)
        receipt.validate_for(request.operation_id, step)
        return wire.ExecuteReply(receipt=receipt)

    @invoke.register
    async def readback(self, request: wire.ReadbackRequest) -> wire.ReadbackReply:
        step, handler, context = self.handler(request)
        if request.receipt:
            request.receipt.validate_for(request.operation_id, step)
        return wire.ReadbackReply(result=await handler.readback(step, request.receipt, context))
