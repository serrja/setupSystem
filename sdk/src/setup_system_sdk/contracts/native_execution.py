"""Release-bound provider evidence for a protected native dispatch."""

from pathlib import Path
from typing import Literal

from pydantic import Field

from setup_system_sdk.contracts.common import ActionId, EntryName, Identifier, Inputs
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.enums.permissions import AuthorizationMethod
from setup_system_sdk.contracts.failures import FailureReport
from setup_system_sdk.contracts.operations import Executor, StepPlan
from setup_system_sdk.contracts.transport import ExecuteRequest


class ProviderBinding(Inputs):
    executor: Executor
    contract_version: str


class NativeFactProvider(Inputs):
    plugin_id: Identifier
    version: str
    release_digest: Digest
    contract_version: str

    def matches(self, binding: ProviderBinding) -> bool:
        release = binding.executor
        return (
            release.plugin_id,
            release.version,
            release.release_digest,
            binding.contract_version,
        ) == (self.plugin_id, self.version, self.release_digest, self.contract_version)


class NativeImplementation(Inputs):
    entry_point: EntryName
    interface: Literal["action", "step"]


class TrustedExecution(Inputs):
    manifest_path: Path
    definition: EntryName
    implementation: NativeImplementation | None
    authorization_method: AuthorizationMethod

    plugin_id: Identifier
    version: str
    release_digest: Digest
    launcher: Path
    launcher_sha256: Digest
    allowed_handlers: frozenset[ActionId]
    resources: dict[Path, Digest] = Field(max_length=4096)
    fact_providers: dict[ActionId, dict[ActionId, NativeFactProvider]]

    def validate_providers(
        self,
        step: StepPlan,
        selected: dict[str, ProviderBinding],
    ) -> None:
        if step.capability:
            return
        expected = self.fact_providers.get(step.handler, {})
        if set(expected) != set(selected) or any(
            not release.matches(selected[capability]) for capability, release in expected.items()
        ):
            raise ValueError(
                "Selected providers differ from those approved for this native handler."
            )


class NativeRequest(ExecuteRequest):
    providers: dict[ActionId, ProviderBinding] = Field(default_factory=dict)


class NativeFailureReply(Inputs):
    kind: Literal["failure"]
    version: Literal["1"]
    report: FailureReport
