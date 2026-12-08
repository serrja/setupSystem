from __future__ import annotations

from typing import Annotated

from pydantic import Field, StrictInt

from setup_system_desktop_theme.models.contract_model import ContractModel
from setup_system_desktop_theme.types.font_name import FontName


class DesktopFonts(ContractModel):
    family: FontName
    emoji_fallback: FontName
    ui_size: Annotated[StrictInt, Field(ge=6, le=48)]
    terminal_size: Annotated[StrictInt, Field(ge=6, le=48)]
    panel_size: Annotated[StrictInt, Field(ge=6, le=48)]
