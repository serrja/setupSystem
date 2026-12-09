"""Stage protected Debian and optional administrator-approved vendor sources."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

from setup_system.sdk.errors import SetupError
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_debian.errors.apt_sources import (
    ERROR_APT_SOURCE_MISSING,
    ERROR_APT_SOURCE_UNSAFE,
)

DEBIAN_SOURCES = Path("/etc/apt/sources.list.d/debian.sources")
CHATGPT_SOURCES = Path("/etc/setup-system/apt/chatgpt.sources")
_FIELDS = frozenset({"types", "uris", "suites", "components", "signed-by"})


def _signed_source(io: ThreadIO, source: Path, maximum_bytes: int) -> tuple[bytes, frozenset[str]]:
    try:
        io.native_files.protected(source, directory=False)
        with source.open("rb") as stream:
            raw = stream.read(maximum_bytes + 1)
        if len(raw) > maximum_bytes:
            raise ValueError
    except FileNotFoundError:
        raise SetupError(ERROR_APT_SOURCE_MISSING, str(source)) from None
    except (OSError, ValueError):
        raise SetupError(ERROR_APT_SOURCE_UNSAFE, str(source)) from None
    try:
        hosts: set[str] = set()
        paragraphs = re.split(r"\r?\n[ \t]*\r?\n", raw.decode("ascii").strip())
        for paragraph in paragraphs:
            values = {}
            for line in paragraph.splitlines():
                if line.startswith("#"):
                    continue
                field, sep, value = line.partition(":")
                key = field.lower()
                if not sep or key not in _FIELDS or key in values or not value.strip():
                    raise ValueError
                values[key] = value.strip()
            if values.keys() != _FIELDS or values["types"] != "deb":
                raise ValueError
            keyrings = [Path(name) for name in values["signed-by"].split()]
            for keyring in keyrings:
                if not keyring.is_absolute() or ".." in keyring.parts:
                    raise ValueError
                io.native_files.protected(keyring, directory=False)
                if not keyring.is_file() or not keyring.stat().st_size:
                    raise ValueError
            for uri in values["uris"].split():
                url = urlsplit(uri)
                if (
                    url.scheme != "https"
                    or url.hostname is None
                    or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", url.hostname)
                    or url.username is not None
                    or url.password is not None
                    or url.port not in (None, 443)
                    or url.query
                    or url.fragment
                ):
                    raise ValueError
                hosts.add(url.hostname)
    except (OSError, ValueError):
        raise SetupError(ERROR_APT_SOURCE_UNSAFE, str(source)) from None
    return raw, frozenset(hosts)


def stage_sources(io: ThreadIO, stage: Path, maximum_bytes: int, *, include_chatgpt: bool) -> None:
    folder = stage / "sources"
    folder.mkdir(mode=0o755)
    debian, distribution_hosts = _signed_source(io, DEBIAN_SOURCES, maximum_bytes)
    (folder / DEBIAN_SOURCES.name).write_bytes(debian)
    if not include_chatgpt:
        return

    vendor, vendor_hosts = _signed_source(io, CHATGPT_SOURCES, maximum_bytes)
    if distribution_hosts & vendor_hosts:
        raise SetupError(
            ERROR_APT_SOURCE_UNSAFE, "ChatGPT and Debian sources require distinct origins"
        )
    (folder / CHATGPT_SOURCES.name).write_bytes(vendor)
    pins = []
    for host in sorted(vendor_hosts):
        pins.append(
            f'Package: chatgpt\nPin: origin "{host}"\nPin-Priority: 990\n\n'
            f'Package: *\nPin: origin "{host}"\nPin-Priority: -1\n'
        )
    (stage / "preferences").write_text("\n".join(pins), encoding="ascii")
