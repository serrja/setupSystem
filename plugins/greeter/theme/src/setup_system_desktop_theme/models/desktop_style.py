from __future__ import annotations

from typing import Annotated

from pydantic import Field, StrictInt

from setup_system_desktop_theme.models.auth_screen import AuthScreen
from setup_system_desktop_theme.models.contract_model import ContractModel
from setup_system_desktop_theme.models.desktop_fonts import DesktopFonts


class DesktopStyle(ContractModel):
    auth_screen: AuthScreen
    fonts: DesktopFonts
    panel_height: Annotated[StrictInt, Field(ge=16, le=128)]
    compact_panel_height: Annotated[StrictInt, Field(ge=16, le=128)]
