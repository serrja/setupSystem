from __future__ import annotations

from setup_system.sdk._validation import ActionId, Inputs


class Requirement(Inputs):
    id: ActionId
