"""Validated Debian capability requests and authorization limits."""

from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator
from setup_system_debian_platform.packages import PackageAction, ServiceAction
from setup_system_sdk.contracts.common import Identifier, Inputs, Values
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.operations import Receipt, StepPlan
from setup_system_sdk.contracts.resources import Resource

from setup_plugin_debian.adapters.apt import PackageName


class PackageRequest(Inputs):
    release_digest: Digest
    consumer: Identifier
    action: (
        Literal[LifecycleAction.INSTALL, LifecycleAction.UPDATE, LifecycleAction.UNINSTALL]
        | PackageAction
        | ServiceAction
    )
    inventory: tuple[PackageName, ...] = Field(default=(), max_length=64)
    inputs: Values = Field(default_factory=dict)
    evidence: tuple[Resource, ...] | None = None


class TerminalOptions(Inputs):
    prompt_timeout_seconds: float = Field(default=30, gt=0)
    idle_timeout_seconds: float = Field(default=90, gt=0)
    termination_grace_seconds: float = Field(default=2, gt=0)


class RecoveryQuery(Inputs):
    """Bind independent package observations to their approved SDK 4 step."""

    operation_id: UUID
    step: StepPlan
    receipt: Receipt

    @model_validator(mode="after")
    def bound_evidence(self) -> Self:
        self.receipt.validate_for(self.operation_id, self.step)
        if self.step.capability != "system.packages" or self.step.executor.plugin_id != "debian":
            raise ValueError("Expected a confirmed Debian package provider step")
        return self
