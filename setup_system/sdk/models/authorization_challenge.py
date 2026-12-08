"""Public authorization prompt payload."""

from __future__ import annotations

from setup_system.sdk._validation import Inputs


class AuthorizationChallenge(Inputs):
    prompt: str
