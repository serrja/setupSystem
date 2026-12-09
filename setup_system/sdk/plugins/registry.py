"""Definitions bind plugin models to their live handlers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING

from setup_system.sdk._validation import Values
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.enums.permission import Permission
from setup_system.sdk.environment import PlatformFactory
from setup_system.sdk.models import Action, Plan, Result, StepPlan
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.plugins.context import PluginContext
from setup_system.sdk.system.provider import Provider

if TYPE_CHECKING:
    from setup_system.sdk.access import AuthorizationBackend


type PlanAction = Callable[[str, PluginSettings, Inputs, PluginContext | None], Awaitable[Plan]]
type ObserveAction = Callable[
    [Plan, PluginSettings, Inputs, PluginContext | None], Awaitable[Result]
]
type ExecuteAction = Callable[[str, PluginSettings, Inputs, Plan, PluginContext], Awaitable[Result]]
type ObserveStep = Callable[[StepPlan, PluginContext], Awaitable[Result]]
type InspectPlugin = Callable[[PluginSettings, PluginContext | None], Awaitable[Result]]
type ChoosePlugin = Callable[
    [str, str, PluginSettings, PluginContext | None], Awaitable[list[str] | None]
]


class CapabilityHandler:
    def __init__(self, handler: Provider, permissions: frozenset[Permission] = frozenset()) -> None:
        self.handler = handler
        self.permissions = permissions


class ActionDefinition:
    def __init__(
        self,
        metadata: Action,
        schema: type[Inputs],
        planner: PlanAction | None = None,
        observe: ObserveAction | None = None,
        *,
        step_readback: ObserveStep | None = None,
        executor: ExecuteAction | None = None,
    ) -> None:
        self.metadata = metadata
        self.schema = schema
        self.planner = planner
        self.observe = observe
        self.step_readback = step_readback
        self.executor = executor

    def validate(self, values: Values) -> Inputs:
        return self.schema.model_validate(values)


class PluginDefinition:
    def __init__(
        self,
        *,
        name: str,
        settings_model: type[PluginSettings],
        inspect: InspectPlugin | None = None,
        choices: ChoosePlugin | None = None,
        actions: tuple[ActionDefinition, ...] = (),
        capabilities: Mapping[str, CapabilityHandler] | None = None,
        authorization: AuthorizationBackend | None = None,
        platform: PlatformFactory | None = None,
    ) -> None:
        self.name = name
        self.authorization = authorization
        self.platform = platform
        self.settings_model = settings_model
        self.inspect = inspect
        self.choices = choices
        registered = {handler.metadata.id: handler for handler in actions}
        if len(registered) != len(actions):
            raise ValueError(f"{name} defines an action more than once")
        self.registry = MappingProxyType(registered)
        self.capabilities = MappingProxyType({} if capabilities is None else dict(capabilities))
        for action in actions:
            if action.metadata.delegate and action.metadata.delegate not in {
                requirement.id for requirement in action.metadata.requires
            }:
                raise ValueError(f"{action.metadata.id} does not declare its delegated capability")
