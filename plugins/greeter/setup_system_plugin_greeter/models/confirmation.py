from __future__ import annotations

from pathlib import Path

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_greeter.models.login_consent import LoginConsent


class Confirmation(Inputs):
    user: str
    boot: str
    consent: LoginConsent
    roots: dict[str, Path]
