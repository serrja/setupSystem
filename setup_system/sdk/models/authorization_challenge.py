"""Public authorization prompt payload."""

from __future__ import annotations

from setup_system.sdk.models.inputs import Inputs


class AuthorizationChallenge(Inputs):
    prompt: str
