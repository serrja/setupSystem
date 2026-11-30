from dataclasses import dataclass

from setup_system_sdk.contracts.common import Values


@dataclass(frozen=True)
class SavedValues:
    values: Values
    revision: str
    version: int
