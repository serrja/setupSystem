"""Bind the pinned provider's verified metadata to the original builder job."""

from __future__ import annotations

import hashlib
import os
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter
from pydantic.alias_generators import to_camel


class BuildTool(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, validate_by_name=True)

    backend: Literal["hatchling.build"] = "hatchling.build"
    backend_version: str
    frontend: Literal["uv"] = "uv"
    frontend_version: str
    version_injection: Literal["uv version --frozen"] = "uv version --frozen"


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


def main() -> None:
    allocation, metadata, destination = map(Path, sys.argv[1:])
    digest = hashlib.sha256(allocation.read_bytes()).hexdigest()
    if (
        digest != os.environ["ALLOCATION_SHA256"]
        or os.environ["SOURCE_SHA"] != os.environ["GITHUB_SHA"]
    ):
        raise ValueError("Release builder identity differs from allocation")
    job_id = os.environ["BUILDER_JOB_ID"]
    if not job_id.isascii() or not job_id.isdecimal():
        raise ValueError("Expected one exact builder job ID")
    receipt = Receipt(
        allocation_sha256=digest,
        run_id=os.environ["GITHUB_RUN_ID"],
        run_attempt=os.environ["GITHUB_RUN_ATTEMPT"],
        source_sha=os.environ["SOURCE_SHA"],
        builder_job_id=job_id,
        build_tool=BuildTool(
            backend_version=version("hatchling"),
            frontend_version=os.environ["UV_VERSION"],
        ),
        files=TypeAdapter(list[dict[str, JsonValue]]).validate_json(metadata.read_bytes()),
    )
    destination.write_text(receipt.model_dump_json(by_alias=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
