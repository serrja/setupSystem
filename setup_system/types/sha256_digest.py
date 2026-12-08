"""A hexadecimal SHA-256 digest."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

Sha256Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
