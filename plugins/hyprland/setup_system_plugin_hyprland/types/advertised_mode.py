from __future__ import annotations

from typing import Annotated

from pydantic import Field

AdvertisedMode = Annotated[
    str, Field(pattern=r"^[1-9][0-9]{1,4}x[1-9][0-9]{1,4}@[0-9]{1,4}(\.[0-9]{1,5})?$")
]
