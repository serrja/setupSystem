"""Verify reviewed wheel archives and resolve dependencies for the selected worker."""

import configparser
import hashlib
import io
import re
import stat
import struct
from dataclasses import dataclass
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import parse_tag
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import Version
from setup_system_sdk import PLUGIN_GROUP
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.manifests import Manifest
from setup_system_sdk.operations.files.generations import bounded_file

from setup_system.domain.releases import ReleaseRecord
from setup_system.infrastructure.plugins.activation_errors import ActivationStage, activation_error
from setup_system.infrastructure.plugins.discovery import RELEASE_BYTES
from setup_system.infrastructure.plugins.runtime_target import RuntimeTarget

WHEEL_BYTES = 128 * 1024 * 1024
EXPANDED_BYTES = 256 * 1024 * 1024
MAX_FILES = 8192


def _members(archive: ZipFile) -> set[str]:
    entries = archive.infolist()
    if len(entries) > MAX_FILES or sum(x.file_size for x in entries) > EXPANDED_BYTES:
        raise ValueError("Wheel exceeds expansion limits")
    names: set[str] = set()
    dirs: set[str] = set()
    for item in entries:
        name = item.filename.rstrip("/")
        path = PurePosixPath(name)
        mode = stat.S_IFMT(item.external_attr >> 16)
        if (
            not name
            or not path.parts
            or path.is_absolute()
            or ".." in path.parts
            or str(path) != name
            or any(ord(c) < 32 or c in "\\:" for c in name)
            or name != item.orig_filename.rstrip("/")
            or item.flag_bits & 1
            or mode not in {0, stat.S_IFDIR, stat.S_IFREG}
            or (mode == stat.S_IFDIR and not item.is_dir())
        ):
            raise ValueError("Unsafe wheel member")
        if name in names or (name in dirs and not item.is_dir()):
            raise ValueError("Duplicate or overlapping wheel member")
        for parent in path.parents:
            if str(parent) in names and str(parent) not in dirs:
                raise ValueError("Wheel member overlaps a file")
            dirs.add(str(parent))
        names.add(name)
        if item.is_dir():
            dirs.add(name)
    return names - dirs


def read_wheel(name: str, payload: bytes) -> tuple[set[str], dict[str, bytes], int, int]:
    distribution, version, _, advertised_tags = parse_wheel_filename(name)
    if len(payload) > WHEEL_BYTES:
        raise ValueError("Wheel exceeds size limit")
    end = payload.rfind(b"PK\x05\x06", max(0, len(payload) - 65557))
    if end < 0 or len(payload) - end < 22:
        raise ValueError("Missing wheel directory")
    _, disk, first_disk, disk_entries, entries, directory_size, offset, comment = (
        struct.unpack_from("<4sHHHHIIH", payload, end)
    )
    if (
        disk
        or first_disk
        or disk_entries != entries
        or entries > MAX_FILES
        or directory_size > 4 * 1024 * 1024
        or offset + directory_size != end
        or end + 22 + comment != len(payload)
    ):
        raise ValueError("Wheel directory exceeds the supported bounds")
    try:
        with ZipFile(io.BytesIO(payload)) as archive:
            files = _members(archive)
            metadata = [p for p in files if re.fullmatch(r"[^/]+\.dist-info/METADATA", p)]
            if len(metadata) != 1:
                raise ValueError("Expected one wheel distribution")
            prefix = metadata[0].removesuffix("/METADATA")
            if prefix != name.split("-")[0] + "-" + name.split("-")[1] + ".dist-info":
                raise ValueError("Wheel metadata directory disagrees with filename")
            if not {f"{prefix}/WHEEL", f"{prefix}/RECORD"} <= files:
                raise ValueError("Incomplete wheel")
            required = {metadata[0], f"{prefix}/WHEEL", f"{prefix}/entry_points.txt"}
            required.update(p for p in files if re.fullmatch(r"[A-Za-z_]\w*/manifest\.json", p))
            data = {}
            for p in required & files:
                if archive.getinfo(p).file_size > RELEASE_BYTES:
                    raise ValueError("Wheel metadata exceeds size limit")
                data[p] = archive.read(p)
            headers = BytesParser().parsebytes(data[metadata[0]], headersonly=True)
            wheel_info = BytesParser().parsebytes(data[f"{prefix}/WHEEL"], headersonly=True)
            wheel_tags = {t for value in wheel_info.get_all("Tag", []) for t in parse_tag(value)}
            if wheel_tags != advertised_tags:
                raise ValueError("Wheel compatibility tags disagree with the filename")
            if (
                canonicalize_name(headers.get("Name", "")) != distribution
                or Version(headers.get("Version", "")) != version
            ):
                raise ValueError("Wheel metadata identity mismatch")
            if any(Requirement(r).url for r in headers.get_all("Requires-Dist", [])):
                raise ValueError("Dependencies must resolve exclusively from reviewed wheels")
            for f in files:
                if (
                    f.endswith(".pth")
                    or f in {"sitecustomize.py", "usercustomize.py"}
                    or any(part.endswith(".data") for part in PurePosixPath(f).parts[:1])
                ):
                    raise ValueError(
                        "Wheel uses an unsupported installation hook or relocated data"
                    )
            return (
                files,
                data,
                len(archive.infolist()),
                sum(e.file_size for e in archive.infolist()),
            )
    except (BadZipFile, NotImplementedError, RuntimeError) as exc:
        raise ValueError("Invalid wheel archive") from exc


class _EntryPoints(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def entry_points(data: bytes) -> _EntryPoints:
    entries = _EntryPoints(interpolation=None)
    try:
        entries.read_string(data.decode())
    except (UnicodeError, configparser.Error) as error:
        raise ValueError("Invalid wheel entry point metadata") from error
    return entries


def wheel_manifest(filename: str, files: set[str], data: dict[str, bytes]) -> Manifest:
    """Inspect the wheel as data, including entry-point and distribution agreement."""
    manifests = [p for p in data if p.endswith("/manifest.json")]
    entry_files = [p for p in data if p.endswith("/entry_points.txt")]
    if len(manifests) != 1 or len(entry_files) != 1:
        raise ValueError("Plugin wheel lacks unambiguous metadata")
    manifest = Manifest.model_validate_json(data[manifests[0]])
    backend_path = manifest.entry_point.partition(":")[0].replace(".", "/")
    module = backend_path.partition("/")[0]
    if (
        manifests[0] != f"{module}/manifest.json"
        or f"{module}/__init__.py" not in files
        or not ({backend_path + ".py", backend_path + "/__init__.py"} & files)
        or Version(manifest.version) != parse_wheel_filename(filename)[1]
    ):
        raise ValueError("Manifest module or version disagrees with wheel")
    entries = entry_points(data[entry_files[0]])
    if not entries.has_section(PLUGIN_GROUP) or dict(entries[PLUGIN_GROUP]) != {
        manifest.id: manifest.entry_point
    }:
        raise ValueError("Wheel entry point disagrees with manifest")
    return manifest


@dataclass(frozen=True)
class DistributionMetadata:
    version: Version
    requirements: tuple[Requirement, ...]
    extras: frozenset[str]


def verify_dependencies(
    primary: str,
    metadata: dict[str, DistributionMetadata],
    target: RuntimeTarget,
) -> None:
    pending = [(primary, frozenset[str]())]
    visited = set()
    while pending:
        name, extras = pending.pop()
        if (name, extras) in visited:
            continue
        visited.add((name, extras))
        package = metadata[name]
        if unknown := extras - package.extras:
            raise activation_error(
                ErrorCode.DEPENDENCY_CONFLICT,
                ActivationStage.CLOSURE,
                f"{name} {package.version} does not provide requested extras: "
                f"{', '.join(sorted(unknown))}.",
            )
        for requirement in package.requirements:
            if requirement.marker and not any(
                requirement.marker.evaluate({**dict(target.markers), "extra": e})
                for e in extras | {""}
            ):
                continue
            dependency = canonicalize_name(requirement.name)
            if dependency not in metadata:
                raise activation_error(
                    ErrorCode.DEPENDENCY_MISSING,
                    ActivationStage.CLOSURE,
                    f"{name} requires {requirement}, missing from this release "
                    f"for {target.description}.",
                )
            if metadata[dependency].version not in requirement.specifier:
                raise activation_error(
                    ErrorCode.DEPENDENCY_CONFLICT,
                    ActivationStage.CLOSURE,
                    f"{name} requires {requirement}. The release pins "
                    f"{dependency} {metadata[dependency].version}.",
                )
            pending.append((dependency, frozenset(map(canonicalize_name, requirement.extras))))
    unreachable = set(metadata) - {name for name, _ in visited}
    if unreachable:
        raise activation_error(
            ErrorCode.DEPENDENCY_CONFLICT,
            ActivationStage.CLOSURE,
            f"Unreachable wheels in this release: {', '.join(sorted(unreachable))}.",
        )


def verify_layout(directory: Path, selected: ReleaseRecord, target: RuntimeTarget) -> None:
    occupied: set[str] = set()
    directories: set[str] = set()
    commands: set[str] = set()
    metadata: dict[str, DistributionMetadata] = {}
    total_entries = 0
    expanded_bytes = 0
    for index, wheel in enumerate(selected.wheels):
        content = bounded_file(directory / wheel.name, WHEEL_BYTES)
        if hashlib.sha256(content).hexdigest() != wheel.sha256:
            raise activation_error(
                ErrorCode.INTEGRITY_MISMATCH,
                ActivationStage.ARCHIVE,
                f"{wheel.name}: SHA-256 differs from the confirmed release.",
            )
        try:
            files, meta, count, expanded = read_wheel(wheel.name, content)
            if index == 0 and wheel_manifest(wheel.name, files, meta) != selected.manifest:
                raise ValueError("Plugin identity differs from the confirmed manifest")
        except (ValueError, OSError, KeyError, UnicodeError) as exc:
            raise activation_error(
                ErrorCode.INVALID_ARCHIVE,
                ActivationStage.ARCHIVE,
                f"Invalid wheel {wheel.name}: {exc}",
            ) from exc
        dist, version, _, _ = parse_wheel_filename(wheel.name)
        (raw,) = [v for path, v in meta.items() if path.endswith(".dist-info/METADATA")]
        headers = BytesParser().parsebytes(raw, headersonly=True)
        interpreter = dict(target.markers)["python_full_version"]
        if interpreter not in SpecifierSet(headers.get("Requires-Python", "")):
            raise activation_error(
                ErrorCode.INCOMPATIBLE_PYTHON,
                ActivationStage.CLOSURE,
                f"{wheel.name} requires Python {headers['Requires-Python']}. "
                f"Selected interpreter: {interpreter}.",
            )
        metadata[dist] = DistributionMetadata(
            version,
            tuple(Requirement(r) for r in headers.get_all("Requires-Dist", [])),
            frozenset(map(canonicalize_name, headers.get_all("Provides-Extra", []))),
        )
        total_entries += count
        expanded_bytes += expanded
        if total_entries > MAX_FILES or expanded_bytes > EXPANDED_BYTES:
            raise ValueError("Wheel closure exceeds aggregate expansion limits")
        for path, data in meta.items():
            if not path.endswith("/entry_points.txt"):
                continue
            entries = entry_points(data)
            if entries.has_section("setup_system.plugin_ui"):
                raise ValueError(
                    "Executable host panels are unsupported. "
                    "Declare action shortcuts in the manifest."
                )
            if index and entries.has_section(PLUGIN_GROUP):
                raise ValueError("Dependency cannot install a second plugin implementation")
            for group in ("console_scripts", "gui_scripts"):
                for command in entries.options(group) if entries.has_section(group) else ():
                    if (
                        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]*", command)
                        or re.fullmatch(r"(pythonw?|pip)([0-9]+([.][0-9]+)*)?", command)
                        or command.casefold().startswith("activate")
                        or command in commands
                    ):
                        raise ValueError("Wheel contains an unsafe or overlapping command")
                    commands.add(command)
        parents = {str(p) for f in files for p in PurePosixPath(f).parents}
        overlaps = (files & (occupied | directories)) | (parents & occupied)
        if overlaps:
            raise activation_error(
                ErrorCode.CONFLICT,
                ActivationStage.ARCHIVE,
                f"{wheel.name} overlaps reviewed paths: {', '.join(sorted(overlaps))}",
            )
        occupied.update(files)
        directories.update(parents)
    verify_dependencies(parse_wheel_filename(selected.wheels[0].name)[0], metadata, target)
