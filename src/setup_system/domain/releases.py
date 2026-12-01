"""Data reviewed before activation and identities selected for worker calls."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Self

from packaging.utils import parse_wheel_filename
from packaging.version import Version
from pydantic import Field, model_validator
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.failures import FailureReport
from setup_system_sdk.contracts.manifests import Manifest
from setup_system_sdk.contracts.operations import Executor


class PluginUnavailableError(ValueError):
    """An active release or compatible provider is missing from the catalog."""


class Wheel(Inputs):
    name: str = Field(max_length=255)
    sha256: Digest
    url: str | None = Field(default=None, max_length=4096)

    @model_validator(mode="after")
    def valid_filename(self) -> Self:
        if not re.fullmatch(r"[A-Za-z0-9._+-]+\.whl", self.name):
            raise ValueError("Expected a local wheel basename")
        parse_wheel_filename(self.name)
        return self


class ReleaseRecord(Inputs):
    manifest: Manifest
    wheels: tuple[Wheel, ...] = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def unique_wheels(self) -> Self:
        names = [parse_wheel_filename(w.name)[0] for w in self.wheels]
        if parse_wheel_filename(self.wheels[0].name)[1] != Version(self.manifest.version):
            raise ValueError("Primary wheel version differs from the release")
        if len(names) != len(set(names)):
            raise ValueError("A release repeats a wheel distribution")
        return self


class SelectedRelease(Protocol):
    @property
    def digest(self) -> str: ...
    @property
    def payload(self) -> bytes: ...
    @property
    def origin(self) -> str | Path: ...
    @property
    def manifest(self) -> Manifest: ...
    def selected(self) -> ReleaseRecord: ...


@dataclass(frozen=True)
class CatalogEntry:
    manifest: Manifest | None
    reason: str = ""
    release: SelectedRelease | None = None
    source: Path | None = None
    disabled: bool = False
    failure: FailureReport | None = None
    active_digest: str | None = None
    available_release: SelectedRelease | None = None


@dataclass(frozen=True)
class Activation:
    python: Path
    manifest: Manifest
    resources: Path
    executor: Executor

    @property
    def digest(self) -> str:
        return self.executor.release_digest
