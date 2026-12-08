from __future__ import annotations

from pathlib import Path

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Project(Inputs):
    project: Path | None = Field(
        default=None,
        title="Project checkout",
        description="Leave empty for the current user's config.",
    )
