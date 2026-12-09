from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue
from pydantic.alias_generators import to_camel

from models.build_tool import BuildTool


class Receipt(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, validate_by_name=True)

    schema_version: Literal[1] = 1
    allocation_sha256: str
    run_id: str
    run_attempt: str
    source_sha: str
    builder_job: Literal["release-builder"] = "release-builder"
    builder_job_id: str
    build_tool: BuildTool
    files: list[dict[str, JsonValue]]
