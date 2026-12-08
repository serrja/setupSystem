from __future__ import annotations

from typing import Annotated

from pydantic import Field

Slug = Annotated[str, Field(pattern="^[a-z][a-z0-9_-]{0,47}$", max_length=48)]
