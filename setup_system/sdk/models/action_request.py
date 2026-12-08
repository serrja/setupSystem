from __future__ import annotations

from pydantic import Field

from setup_system.sdk._validation import Inputs, Values


class ActionRequest(Inputs):
    plugin_id: str
    action_id: str
    inputs: Values = Field(default_factory=dict, repr=False)
    overrides: Values = Field(default_factory=dict, repr=False)
