"""A selected operation with its checked platform facts and reviewed step."""

from __future__ import annotations

from uuid import UUID

from setup_system.sdk._validation import ActionId, Identifier
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.models.step_plan import StepPlan
from setup_system.sdk.models.user_paths import UserPaths


class NativeAction(Inputs):
    operation_id: UUID
    plugin_id: Identifier
    action_id: ActionId
    user: UserPaths
    step: StepPlan
