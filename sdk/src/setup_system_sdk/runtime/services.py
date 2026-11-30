"""Default executable inspection, manual instructions and provider delegation."""

from __future__ import annotations

import os
from collections.abc import Mapping
from enum import StrEnum
from typing import ClassVar

import anyio

from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import (
    FileResourceKind,
    ResourceOwnership,
)
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.delegation import delegated_plan


class ActionServices:
    """Local inspection and mutation services supplied to registered action handlers."""

    executable = ""
    manual: ClassVar[Mapping[StrEnum, str]] = {}

    def __init__(self, context: PluginContext | None = None) -> None:
        self.context = context
        self.holdings = context.holdings if context else ()

    @property
    def io(self) -> WorkerThreadIO:
        if self.context is None:
            raise ValueError("Bind the plugin to a worker request before executing a tool")
        return self.context.io

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        present = await anyio.to_thread.run_sync(os.access, self.executable, os.X_OK)
        return Result(
            outcome=Outcome.NO_CHANGES,
            message="Program present" if present else "Program executable unavailable",
            resources=[
                Resource(
                    kind=FileResourceKind.EXECUTABLE,
                    identity=self.executable,
                    ownership=ResourceOwnership.PREEXISTING,
                )
            ]
            if present
            else [],
        )

    async def plan(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        if context and context.action and context.action.delegate:
            return await delegated_plan(action_id, inputs, context)
        if action_id == LifecycleAction.CHECK:
            present = await anyio.to_thread.run_sync(os.access, self.executable, os.X_OK)
            return Plan(
                outcome=Outcome.NO_CHANGES if present else Outcome.BLOCKED,
                summary="Program present" if present else "Program executable unavailable",
                resources=[],
            )
        if action_id in self.manual:
            return Plan(
                outcome=Outcome.NEEDS_USER_ACTION,
                summary=next(message for key, message in self.manual.items() if key == action_id),
                resources=[],
            )
        raise ValueError("Unknown action")

    async def verify(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        return Result(outcome=Outcome.UNKNOWN_OUTCOME, message="Readback unavailable")

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str]:
        return []
