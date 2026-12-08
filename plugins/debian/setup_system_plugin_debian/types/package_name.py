from __future__ import annotations

from typing import Annotated

from pydantic import Field

PackageName = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9+.-]+$", max_length=128)]
