from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class BuildTool(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, validate_by_name=True)

    backend: Literal["hatchling.build"] = "hatchling.build"
    backend_version: str
    frontend: Literal["uv"] = "uv"
    frontend_version: str
    version_injection: Literal["uv version --frozen"] = "uv version --frozen"
