from __future__ import annotations

from pydantic import Field

from setup_system.sdk.models.action_request import ActionRequest
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.models.plan import Plan


class Preview(Inputs):
    request: ActionRequest = Field(repr=False)
    plan: Plan
    settings_digest: str
