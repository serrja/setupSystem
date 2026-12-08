from __future__ import annotations

from setup_system.sdk.plugins import ContractModel
from setup_system_debian_platform.models.clock_snapshot import ClockSnapshot
from setup_system_debian_platform.models.encryption_snapshot import EncryptionSnapshot


class SystemSnapshot(ContractModel):
    encryption: EncryptionSnapshot
    clock: ClockSnapshot
