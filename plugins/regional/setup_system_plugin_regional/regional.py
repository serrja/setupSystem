"""Read and apply Debian's native timezone, keyboard and locale settings."""

from __future__ import annotations

import re
import stat
import subprocess
from pathlib import Path

from setup_system_debian_platform import xkb
from setup_system_debian_platform.clock import timezone_file, validate_timezone
from setup_system_debian_platform.system_facts import InspectionPaths

from setup_system.sdk.errors import SetupError
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_regional.native_errors import (
    ERROR_APPLY_FAILED,
    ERROR_CHANGE_STALE,
    ERROR_CONFIGURATION_AMBIGUOUS,
    ERROR_READBACK_MISMATCH,
    ERROR_SELECTION_INVALID,
)
from setup_system_plugin_regional.types.regional_kind import RegionalKind

KEYBOARD = Path("/etc/default/keyboard")
LOCALE = Path("/etc/locale.conf")
LOCALE_GEN = Path("/etc/locale.gen")
SUPPORTED = Path("/usr/share/i18n/SUPPORTED")


def _generated(io: ThreadIO, value: str) -> bool:
    return (
        value.lower().replace("utf-8", "utf8")
        in _command(io, ["/usr/bin/locale", "-a"]).lower().splitlines()
    )


def _generate(io: ThreadIO, value: str) -> None:
    if _generated(io, value):
        return
    entry = value + " UTF-8"
    if entry not in SUPPORTED.read_text().splitlines():
        raise SetupError(ERROR_SELECTION_INVALID)
    io.native_files.protected(LOCALE_GEN, directory=False)
    original = LOCALE_GEN.read_bytes() if LOCALE_GEN.is_file() else b""
    if entry not in original.decode().splitlines():
        io.native_files.write(
            LOCALE_GEN,
            original.rstrip(b"\n") + b"\n" + entry.encode() + b"\n",
            stat.S_IMODE(LOCALE_GEN.stat().st_mode) if LOCALE_GEN.exists() else 0o644,
        )
    _command(io, ["/usr/sbin/locale-gen", "--keep-existing"])
    if not _generated(io, value):
        raise SetupError(ERROR_READBACK_MISMATCH)


def _value(path: Path, key: str) -> str | None:
    if not path.exists():
        return None
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 65536:
        raise SetupError(ERROR_CONFIGURATION_AMBIGUOUS)
    values = re.findall(rf"(?m)^{key}=(.*)$", path.read_text())
    if len(values) > 1:
        raise SetupError(ERROR_CONFIGURATION_AMBIGUOUS)
    return values[0].strip().strip("\"'") if values else None


def equivalent(setting: str, observed: str | None, desired: str) -> bool:
    if observed is None:
        return False
    if setting == "timezone":
        zoneinfo = InspectionPaths().zoneinfo
        return (zoneinfo / observed).resolve() == (zoneinfo / desired).resolve()
    if setting == "locale":
        return observed.lower().replace("utf-8", "utf8") == desired.lower().replace("utf-8", "utf8")
    return observed == desired


def actual(setting: str) -> str | None:
    if setting == "timezone":
        paths = InspectionPaths()
        return timezone_file(paths) if paths.localtime.is_file() else None
    if setting == "keyboard":
        return _value(KEYBOARD, "XKBLAYOUT")
    if setting == "locale":
        return _value(LOCALE, "LANG")
    raise SetupError(ERROR_SELECTION_INVALID)


def _command(io: ThreadIO, args: list[str]) -> str:
    return io.command(
        args,
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root", "LC_ALL": "C"},
    ).stdout


def validate(io: ThreadIO, setting: str, value: str | None) -> str:
    if not isinstance(value, str):
        raise SetupError(ERROR_SELECTION_INVALID)
    if setting == "timezone" and validate_timezone(value) == value:
        return value
    if setting == "keyboard":
        layouts = value.split(",")
        xkb.validate_layouts(layouts)
        return value
    if setting == "locale" and re.fullmatch(r"(?:C|[a-z]{2,3}_[A-Z]{2})\.UTF-8", value):
        if not _generated(io, value) and (
            not SUPPORTED.is_file() or value + " UTF-8" not in SUPPORTED.read_text().splitlines()
        ):
            raise SetupError(ERROR_SELECTION_INVALID)
        return value
    raise SetupError(ERROR_SELECTION_INVALID)


def apply(io: ThreadIO, setting: RegionalKind, value: str | None, expected: str | None) -> None:
    desired = validate(io, setting, value)
    before = actual(setting)
    if equivalent(setting, before, desired):
        return
    if before != expected:
        raise SetupError(ERROR_CHANGE_STALE)
    path = {"keyboard": KEYBOARD, "locale": LOCALE}.get(setting)
    original = b""
    if path is not None:
        io.native_files.protected(path, directory=False)
        if path.exists():
            info = path.stat()
            if info.st_nlink != 1 or not stat.S_ISREG(info.st_mode):
                raise SetupError(ERROR_CONFIGURATION_AMBIGUOUS)
            original = path.read_bytes()
    try:
        if setting == "timezone":
            _command(io, ["/usr/bin/timedatectl", "set-timezone", desired])
        elif setting == "locale":
            _generate(io, desired)
            _command(io, ["/usr/sbin/update-locale", "LANG=" + desired])
        else:
            text = original.decode()
            matches = re.findall(r"(?m)^\s*XKBLAYOUT\s*=.*$", text)
            if len(matches) > 1 or (
                matches and not matches[0].lstrip("\n").startswith("XKBLAYOUT=")
            ):
                raise SetupError(ERROR_CONFIGURATION_AMBIGUOUS)
            replacement = f'XKBLAYOUT="{desired}"'
            if matches:
                text = re.sub(r"(?m)^XKBLAYOUT=.*$", replacement, text)
            else:
                text = text.rstrip("\n") + "\n" + replacement + "\n"
            mode = stat.S_IMODE(KEYBOARD.stat().st_mode) if KEYBOARD.exists() else 0o644
            io.native_files.write(KEYBOARD, text.encode(), mode)
            _command(io, ["/usr/bin/setupcon", "--keyboard-only", "--save-only"])
        if not equivalent(setting, actual(setting), desired):
            raise SetupError(ERROR_READBACK_MISMATCH)
    except (OSError, ValueError, SetupError, subprocess.SubprocessError) as exc:
        raise SetupError(ERROR_APPLY_FAILED) from exc
