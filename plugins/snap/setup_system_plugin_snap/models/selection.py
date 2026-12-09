"""Application identities selected by one Snap action."""

from pydantic import Field, field_validator

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_snap.types.catalog_types import SnapName


class Selection(Inputs):
    applications: list[SnapName] = Field(
        min_length=1,
        max_length=24,
        title="Catalog applications",
        description="Select one or more approved applications from the Snap Store catalog.",
        json_schema_extra={"ui": {"widget": "selection_list", "choice_provider": "applications"}},
    )

    @field_validator("applications")
    @classmethod
    def catalog_members(cls, names: list[str]) -> list[str]:
        if len(names) != len(set(names)):
            raise ValueError("Select distinct applications from the approved catalog")
        return sorted(names)
