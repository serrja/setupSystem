from __future__ import annotations

from typing import Annotated

from pydantic import Field

Domain = Annotated[
    str,
    Field(
        pattern=r"^([a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}$", max_length=253
    ),
]
