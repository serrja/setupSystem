from __future__ import annotations

from setup_system.sdk._validation import ActionId
from setup_system.sdk.models.inputs import Inputs


class Requirement(Inputs):
    id: ActionId
