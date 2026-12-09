from __future__ import annotations

from uuid import UUID

from setup_system.sdk.enums.operation_status import OperationStatus
from setup_system.sdk.models.inputs import Inputs


class Operation(Inputs):
    id: UUID
    plugin_id: str
    status: OperationStatus
    can_cancel: bool
