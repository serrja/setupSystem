"""Validate local IANA zone data and inspect time synchronization providers."""

from __future__ import annotations

import subprocess

from setup_system_debian_platform.clock import timezone_file, validate_timezone
from setup_system_debian_platform.system_facts import ClockSnapshot, InspectionPaths

from setup_system_plugin_debian.adapters.inspection_commands import (
    TIME_PROVIDERS,
    InspectionRunner,
    read_query,
)


def inspect_clock(run: InspectionRunner, paths: InspectionPaths) -> ClockSnapshot:
    output = read_query(
        run,
        [
            "/usr/bin/timedatectl",
            "show",
            "--all",
            "--property=Timezone,NTP,NTPSynchronized,LocalRTC,CanNTP",
        ],
    )
    values: dict[str, str] = {}
    if output is not None:
        for line in output.splitlines():
            key, separator, value = line.partition("=")
            if not separator or key in values:
                values.clear()
                break
            values[key] = value
    timezone = timezone_file(paths)
    if values.get("Timezone"):
        try:
            timezone = validate_timezone(values["Timezone"], zoneinfo_root=paths.zoneinfo)
        except ValueError:
            pass
    boolean = {"yes": True, "no": False}
    providers: list[str] = []
    known = True
    for package in TIME_PROVIDERS:
        try:
            result = run(["/usr/bin/dpkg-query", "--show", "--showformat=${Status}", package])
        except (OSError, subprocess.SubprocessError):
            known = False
            continue
        if result.returncode == 0 and result.stdout == "install ok installed":
            providers.append(package)
        elif result.returncode != 1:
            known = False
    return ClockSnapshot(
        timezone=timezone,
        ntp_enabled=boolean.get(values.get("NTP", "")),
        synchronized=boolean.get(values.get("NTPSynchronized", "")),
        rtc_local=boolean.get(values.get("LocalRTC", "")),
        can_ntp=boolean.get(values.get("CanNTP", "")),
        providers=tuple(providers),
        providers_known=known,
    )
