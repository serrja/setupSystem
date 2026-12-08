from __future__ import annotations

from typing import Annotated

from pydantic import Field

FontName = Annotated[str, Field(pattern=r"^[A-Za-z0-9 ]{1,48}$")]
