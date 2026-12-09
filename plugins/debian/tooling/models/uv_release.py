"""The identity of a reviewed uv release archive."""

from __future__ import annotations

from setup_system.sdk.models.inputs import Inputs


class UvRelease(Inputs):
    archive_name: str
    digest: str
