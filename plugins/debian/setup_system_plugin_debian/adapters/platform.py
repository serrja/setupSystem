"""Match the supported Debian distribution and kernel architecture before any system write."""

from __future__ import annotations

import hashlib
import platform
from collections.abc import Mapping
from pathlib import Path
from uuid import UUID

from setup_system.sdk.processes import ThreadIO


def architecture(machine: str) -> str:
    return {"x86_64": "amd64", "aarch64": "arm64"}.get(machine, machine)


def target(release: Mapping[str, str], machine: str, dpkg_arch: str | None) -> tuple[str, bool]:
    arch = architecture(machine)
    supported = (
        release.get("ID") == "debian"
        and release.get("VERSION_ID") == "13"
        and release.get("VERSION_CODENAME") == "trixie"
        and arch in {"amd64", "arm64"}
        and dpkg_arch == arch
    )
    return arch, supported


def get_release() -> dict[str, str]:
    return platform.freedesktop_os_release()


def current_target(io: ThreadIO, release: Mapping[str, str] | None = None) -> tuple[str, bool]:
    facts = get_release() if release is None else release
    machine = platform.machine()
    dpkg_arch = None
    if facts.get("ID") == "debian":
        dpkg_arch = io.command(
            ["/usr/bin/dpkg", "--print-architecture"],
            timeout=5,
        ).stdout.strip()
    return target(facts, machine, dpkg_arch)


def current_boot_identity() -> str:
    identity = UUID(Path("/proc/sys/kernel/random/boot_id").read_text().strip())
    return hashlib.sha256(b"setup-system:admin:v1\x00" + identity.bytes).hexdigest()
