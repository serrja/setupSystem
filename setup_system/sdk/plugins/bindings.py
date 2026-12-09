"""Bind typed local action functions to validated plugin calls."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Concatenate

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.models import Action, Plan, Result
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.plugins.context import PluginContext
from setup_system.sdk.plugins.registry import ActionDefinition
from setup_system.sdk.processes.thread import ThreadIO


class ActionCall[S: PluginSettings, I: Inputs]:
    def __init__(
        self, action_id: str, settings: S, inputs: I, context: PluginContext | None
    ) -> None:
        self.action_id = action_id
        self.settings = settings
        self.inputs = inputs
        self.context = context

    @property
    def io(self) -> ThreadIO:
        if self.context is None:
            raise ValueError("This action requires a plugin context")
        return self.context.io


def bounded[S: PluginSettings, I: Inputs, **P, T](
    fn: Callable[Concatenate[ActionCall[S, I], P], T],
) -> Callable[Concatenate[ActionCall[S, I], P], Awaitable[T]]:
    """Bind the action to the worker supplied by its call context."""

    @wraps(fn)
    async def invoke(call: ActionCall[S, I], /, *args: P.args, **kwargs: P.kwargs) -> T:
        return await call.io.work(fn, call, *args, **kwargs)

    return invoke


def bounded_method[M, S: PluginSettings, I: Inputs, **P, T](
    fn: Callable[Concatenate[M, ActionCall[S, I], P], T],
) -> Callable[Concatenate[M, ActionCall[S, I], P], Awaitable[T]]:
    @wraps(fn)
    async def invoke(owner: M, call: ActionCall[S, I], /, *args: P.args, **kwargs: P.kwargs) -> T:
        return await call.io.work(fn, owner, call, *args, **kwargs)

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
