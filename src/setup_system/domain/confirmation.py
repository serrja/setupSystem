"""Host-owned routing evidence retained alongside the SDK confirmation."""

import hashlib
import hmac
import json
from typing import Self

from pydantic import Field
from setup_system_sdk.contracts.common import ActionId, Inputs
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.native_execution import ProviderBinding as ProviderBinding
from setup_system_sdk.contracts.operations import Executor, Snapshot


class ConfirmedSnapshot(Snapshot):
    providers: dict[ActionId, ProviderBinding] = Field(default_factory=dict)

    def worker_snapshot(self) -> Snapshot:
        """Send only current SDK fields to the selected worker."""
        return Snapshot.model_validate(self.model_dump(exclude={"providers"}))

    def executors(self) -> set[Executor]:
        return {
            self.executor,
            *(s.executor for s in self.plan.steps),
            *(p.executor for p in self.providers.values()),
        }


class Approval(Inputs):
    """Detached bytes shown for confirmation and checked again at execution."""

    payload: bytes
    sha256: Digest

    @classmethod
    def capture(cls, snapshot: ConfirmedSnapshot) -> Self:
        values = snapshot.model_dump(mode="json")
        for step in values["plan"]["steps"]:
            step["permissions"].sort()
        payload = json.dumps(
            values, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
        return cls(payload=payload, sha256=hashlib.sha256(payload).hexdigest())

    def open(self) -> ConfirmedSnapshot:
        if not hmac.compare_digest(hashlib.sha256(self.payload).hexdigest(), self.sha256):
            raise ValueError("The confirmed snapshot digest differs from the reviewed bytes")
        snapshot = ConfirmedSnapshot.model_validate_json(self.payload)
        if self.capture(snapshot).payload != self.payload:
            raise ValueError("The confirmed snapshot has a noncanonical representation")
        return snapshot
