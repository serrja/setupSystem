from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from setup_system.sdk.types import PathAbs


class AppPaths(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    config_dir: PathAbs
    data_dir: PathAbs
    cache_dir: PathAbs
