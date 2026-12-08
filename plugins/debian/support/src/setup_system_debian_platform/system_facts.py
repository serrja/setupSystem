"""Observed clock and storage facts reported to the setup application."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, StrictInt

from setup_system_debian_platform.enums.encryption_state import EncryptionState as EncryptionState
from setup_system_debian_platform.models.clock_snapshot import ClockSnapshot as ClockSnapshot
from setup_system_debian_platform.models.encryption_info import EncryptionInfo as EncryptionInfo
from setup_system_debian_platform.models.encryption_snapshot import (
    EncryptionSnapshot as EncryptionSnapshot,
)
from setup_system_debian_platform.models.inspection_paths import InspectionPaths as InspectionPaths
from setup_system_debian_platform.models.system_snapshot import SystemSnapshot as SystemSnapshot

FileMode = Annotated[StrictInt, Field(ge=0, le=0o7777)]
