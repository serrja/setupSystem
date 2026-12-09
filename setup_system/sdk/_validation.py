from __future__ import annotations

from typing import Annotated

from pydantic import Field, JsonValue

Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
ActionId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.-]{0,79}$")]
EntryName = Annotated[
    str, Field(pattern=r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*:[A-Za-z][A-Za-z0-9_]*$")
]
Values = dict[str, JsonValue]
