"""Portable inputs for exact reviewed package selection."""

from __future__ import annotations

from pydantic import Field

from setup_system.sdk.models.inputs import Inputs


class PackageSelection(Inputs):
    packages: list[str] = Field(
        min_length=1,
        max_length=64,
        description="Enter the exact installed package names to review for removal.",
    )
