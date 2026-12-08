from __future__ import annotations

from pydantic import ConfigDict
from setup_system_debian_platform.system_facts import SystemSnapshot
from setup_system_plugin_linux.posix.account_identity import TargetUser

from setup_system.sdk.plugins import ContractModel, FrozenMap
from setup_system_plugin_greeter.models.desktop_file import DesktopFile
from setup_system_plugin_greeter.models.login_consent import LoginConsent


class DesktopPlan(ContractModel):
    model_config = ConfigDict(strict=True)
    target: TargetUser
    environment: FrozenMap[str, str]
    files: tuple[DesktopFile, ...]
    snapshot: SystemSnapshot
    consent: LoginConsent

    @property
    def previous_target(self) -> str:
        return self.consent.previous_target
