"""Capability messages and the handler contract implemented by their owner."""

from __future__ import annotations

from setup_system.sdk._validation import ActionId, Identifier, Values
from setup_system.sdk.models.inputs import Inputs


class CapabilityRequest(Inputs):
    capability: ActionId
    step_key: Identifier
    payload: Values
