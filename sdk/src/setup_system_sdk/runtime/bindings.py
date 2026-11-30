"""Bind typed local action functions to validated worker requests."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import wraps

from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.manifests import Action
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition


@dataclass(frozen=True)
class ActionCall[S: PluginSettings, I: Inputs]:
    action_id: str
    settings: S
    inputs: I
    context: PluginContext | None

    @property
    def holdings(self) -> tuple[Resource, ...]:
        return self.context.holdings if self.context else ()

    @property
    def io(self) -> WorkerThreadIO:
        if self.context is None:
            raise ValueError("This action requires a worker execution context")
        return self.context.io


def bounded[**P, T](fn: Callable[P, T]) -> Callable[P, Awaitable[T]]:
    """Adapt a blocking native or filesystem operation to the bounded worker pool."""

    @wraps(fn)
    async def invoke(*args: P.args, **kwargs: P.kwargs) -> T:
        return await run_sync(fn, *args, **kwargs)

    return invoke


def local_action[S: PluginSettings, I: Inputs](
    metadata: Action,
    settings_model: type[S],
    input_model: type[I],
    planner: Callable[[ActionCall[S, I]], Awaitable[Plan]],
    observer: Callable[[ActionCall[S, I], Plan], Awaitable[Result]] | None = None,
    executor: Callable[[ActionCall[S, I], Plan], Awaitable[Result]] | None = None,
) -> ActionDefinition:
    def call(
        settings: PluginSettings, inputs: Inputs, context: PluginContext | None
    ) -> ActionCall[S, I]:
        return ActionCall(
            metadata.id,
            settings_model.model_validate(settings),
            input_model.model_validate(inputs),
            context,
        )

    async def plan(
        action: str, settings: PluginSettings, inputs: Inputs, context: PluginContext | None
    ) -> Plan:
        return await planner(call(settings, inputs, context))

    async def verify(
        proposal: Plan, settings: PluginSettings, inputs: Inputs, context: PluginContext | None
    ) -> Result:
        if observer is None:
            raise ValueError(f"No execution readback for {metadata.id}")
        return await observer(call(settings, inputs, context), proposal)

    async def execute(
        action: str,
        settings: PluginSettings,
        inputs: Inputs,
        proposal: Plan,
        context: PluginContext,
    ) -> Result:
        if executor is None:
            raise ValueError(f"No local mutation for {metadata.id}")
        return await executor(call(settings, inputs, context), proposal)

    wraps(planner)(plan)
    if observer:
        wraps(observer)(verify)
    if executor:
        wraps(executor)(execute)
    return ActionDefinition(
        metadata, input_model, plan, verify, executor=execute if executor else None
    )
