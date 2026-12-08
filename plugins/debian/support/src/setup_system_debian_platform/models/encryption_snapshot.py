from __future__ import annotations

from setup_system.sdk.plugins import ContractModel
from setup_system_debian_platform.models.encryption_info import EncryptionInfo


class EncryptionSnapshot(ContractModel):
    root: EncryptionInfo
    home: EncryptionInfo
