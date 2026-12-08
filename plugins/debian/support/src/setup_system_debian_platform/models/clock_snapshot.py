from __future__ import annotations

from pydantic import StrictBool

from setup_system.sdk.plugins import ContractModel


class ClockSnapshot(ContractModel):
    """Current clock properties and installed (not necessarily active) time providers."""

    timezone: str | None
    ntp_enabled: StrictBool | None = None
    synchronized: StrictBool | None = None
    rtc_local: StrictBool | None = None
    can_ntp: StrictBool | None = None
    providers: tuple[str, ...] = ()
    providers_known: StrictBool = False
