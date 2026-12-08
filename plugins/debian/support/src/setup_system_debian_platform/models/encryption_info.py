from __future__ import annotations

from setup_system.sdk.plugins import ContractModel
from setup_system_debian_platform.enums.encryption_state import EncryptionState


class EncryptionInfo(ContractModel):
    state: EncryptionState
    layers: tuple[str, ...]
    detail: str
