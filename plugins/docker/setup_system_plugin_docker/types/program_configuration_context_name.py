from __future__ import annotations

from typing import Annotated

from pydantic import Field

ContextName = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}$")]
