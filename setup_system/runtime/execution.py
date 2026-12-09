"""Revalidate the confirmed plan, authorize execution and verify readback."""

from __future__ import annotations

import asyncio
from uuid import UUID

from pydantic import SecretBytes

from setup_system.diagnostics import Redactor, present_error, secret_values
from setup_system.errors.catalog import (
    ERROR_ACTION_HANDLER_UNAVAILABLE,
)
from setup_system.runtime.access_service import AccessService
from setup_system.runtime.action_planning import prepare_action
from setup_system.runtime.call_context import CallContexts
from setup_system.runtime.errors import (
    ERROR_NATIVE_STEP_SCOPE,
    ERROR_PLAN_CHANGED,
    ERROR_READBACK_SCOPE,
)
from setup_system.runtime.registry import Registry
from setup_system.runtime.review import Review, settings_digest
from setup_system.sdk.access import (
    AuthorizationChallenge,
    Interaction,
    NativeAction,
    Permission,
)
from setup_system.sdk.application import (
    Preview,
)
from setup_system.sdk.errors import SetupError
from setup_system.sdk.errors.action import ActionError
from setup_system.sdk.paths import require_user_paths
from setup_system.sdk.plugins import (
    CancellationPolicy,
    Outcome,
    Plan,
    Result,
    StepPlan,
    StepReview,
)


def _validate_readback(plan: Plan, result: Result) -> Result:
    expected = {(row.kind, row.identity): row for row in plan.resources}
    observations = {(row.kind, row.identity): row for row in result.resources}
    if len(observations) != len(result.resources) or observations.keys() - expected.keys():
        raise SetupError(ERROR_READBACK_SCOPE)
    complete = result.outcome in {Outcome.COMPLETE, Outcome.CHANGED, Outcome.NO_CHANGES}
    if complete and (
        observations.keys() != expected.keys() or any(not row.verified for row in result.resources)
    ):
        return result.model_copy(
            update={
                "outcome": Outcome.PARTIAL,
                "message": result.message + "\nReadback did not verify every reviewed resource.",
            }
        )
    for key, row in observations.items():
        if row.verified:
            expected[key].validate_observation(row)
    return result


class Execution:
    def __init__(self, registry: Registry, review: Review, contexts: CallContexts) -> None:
        self.registry = registry
        self.review = review
        self.contexts = contexts

    async def execute(
        self, operation_id: UUID, preview: Preview, interaction: Interaction
    ) -> Result:
        request = preview.request
        secrets = set(
            (*self.review.secrets, *secret_values({**request.inputs, **request.overrides}))
        )

        async def authorize(challenge: AuthorizationChallenge) -> SecretBytes | None:
            secret = await interaction(challenge)
            if secret is not None:
                secrets.add(secret.get_secret_value().decode(errors="replace"))
            return secret

        try:
            plugin, settings, inputs, context, enabled = await self.review.prepare(request)
            secrets.update(secret_values(settings.model_dump()))
            bound = plugin.bind(context)
            action = bound.registry[request.action_id]
            fresh = await prepare_action(action, settings, inputs, context)
            if fresh != preview.plan or settings_digest(settings) != preview.settings_digest:
                raise SetupError(ERROR_PLAN_CHANGED)
            binding = (
                self.registry.authorization(enabled)
                if Permission.ROOT in action.metadata.permissions
                else None
            )
            backend = None
            backend_settings = None
            if binding is not None:
                owner, backend = binding
                backend_settings = await asyncio.to_thread(
                    self.review.plugin_configuration.resolve, self.registry.plugin(owner)
                )
            access = AccessService(backend, require_user_paths(self.contexts.user))
            access.check(action.metadata.permissions, action.metadata.permissions)
            steps = fresh.steps
            if not steps and Permission.ROOT in action.metadata.permissions:
                steps = (
                    StepPlan(
                        step_key=action.metadata.step_key,
                        plugin_id=request.plugin_id,
                        handler=request.action_id,
                        permissions=frozenset(action.metadata.permissions),
                        cancellation=CancellationPolicy.SAFE_BOUNDARY,
                        resources=tuple(fresh.resources),
                        review=StepReview.from_plan(fresh),
                        payload={
                            "settings": settings.model_dump(mode="json"),
                            "inputs": inputs.model_dump(mode="json"),
                        },
                    ),
                )
            if steps:
                for step in steps:
                    if step.capability is None and (
                        step.plugin_id != request.plugin_id or step.handler != request.action_id
                    ):
                        raise SetupError(ERROR_NATIVE_STEP_SCOPE)
                    access.check(action.metadata.permissions, step.permissions)
                    if step.capability is not None:
                        owner, provider = self.registry.provider(step.capability, enabled)
                        if owner != step.plugin_id or not step.permissions <= provider.permissions:
                            raise SetupError(ERROR_NATIVE_STEP_SCOPE)
                    if Permission.ROOT not in step.permissions:
                        raise SetupError(ERROR_NATIVE_STEP_SCOPE)
                    result = await access.execute(
                        NativeAction(
                            operation_id=operation_id,
                            plugin_id=request.plugin_id,
                            action_id=request.action_id,
                            user=require_user_paths(self.contexts.user),
                            step=step,
                        ),
                        authorize,
                        backend_settings,
                    )
                    if result.outcome not in {
                        Outcome.COMPLETE,
                        Outcome.CHANGED,
                        Outcome.NO_CHANGES,
                    }:
                        return result
                if len(steps) == 1 and steps[0].capability is not None:
                    _, cap = self.registry.provider(steps[0].capability, enabled)
                    return await cap.handler.readback(
                        steps[0],
                        await self.contexts.for_provider(steps[0].plugin_id, context.providers),
                    )
            else:
                if action.executor is None:
                    raise SetupError(ERROR_ACTION_HANDLER_UNAVAILABLE)
                result = await action.executor(request.action_id, settings, inputs, fresh, context)
                if result.outcome not in {
                    Outcome.COMPLETE,
                    Outcome.CHANGED,
                    Outcome.NO_CHANGES,
                    Outcome.NEEDS_REBOOT,
                }:
                    return result
            if action.observe is None:
                raise SetupError(ERROR_ACTION_HANDLER_UNAVAILABLE, request.action_id)
            observed = await action.observe(fresh, settings, inputs, context)
            return _validate_readback(fresh, observed)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            raise ActionError(present_error(error, Redactor(secrets))) from None
