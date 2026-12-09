"""One reviewed local document selected for a configuration action."""

from __future__ import annotations

from setup_system.sdk.plugins import Digest, Inputs
from setup_system.sdk.types import PathAbs


class PolicySource(Inputs):
    path: PathAbs
    sha256: Digest
