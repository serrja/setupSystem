"""Typed inputs and settings for this plugin."""

from __future__ import annotations

import tomllib
from importlib.resources import files

from pydantic import Field, field_validator

from setup_system.sdk.plugins import Inputs
from setup_system.sdk.settings import PluginSettings


class Settings(PluginSettings):
    choice_limit: int = Field(
        default=100,
        gt=0,
        description="Maximum suggestions per search. Filter to see additional candidates.",
    )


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
        rows = catalog()
        if rows is None:
            raise ValueError("The package cleanup catalog is empty")
        if len(set(names)) != len(names) or not set(names) <= rows.keys():
            raise ValueError("Select distinct candidates from the plugin catalog.")
        return names


class PurgeCandidates(Candidates):
    """Require absence of package configuration during purge readback."""


def catalog() -> dict[str, object] | None:
    """Read the available candidates, or return None for an empty catalog."""
    raw = files("setup_plugin_cleanup").joinpath("resources", "candidates.toml").read_text()
    rows = dict(tomllib.loads(raw)["candidates"])
    return rows if rows else None
