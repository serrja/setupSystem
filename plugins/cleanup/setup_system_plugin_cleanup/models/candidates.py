from __future__ import annotations

from pydantic import Field, field_validator

from setup_system.sdk.plugins import Inputs


class Candidates(Inputs):
    packages: list[str] = Field(
        title="Removal candidates",
        min_length=1,
        max_length=64,
        description="Select packages for removal. Filter the catalog for more candidates.",
        json_schema_extra={
            "ui": {
                "widget": "selection_list",
                "choice_provider": "candidates",
                "allow_custom": False,
            }
        },
    )

    @field_validator("packages")
    @classmethod
    def reviewed(cls, names: list[str]) -> list[str]:
        if len(set(names)) != len(names):
            raise ValueError("Select distinct packages.")
        return names
