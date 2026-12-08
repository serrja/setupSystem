"""Build the package from the reviewed wheel inventory and offline environment."""

from __future__ import annotations

import gzip
import hashlib
import re
import shutil
import stat
import subprocess
import tempfile
from configparser import ConfigParser
from email.parser import Parser
from pathlib import Path, PurePosixPath
from typing import Annotated
from zipfile import ZipFile

import typer
from packaging.utils import parse_wheel_filename

PACKAGE = Path(__file__).resolve().parent
RESOURCES = PACKAGE.parent / "setup_system_plugin_debian/resources"
RUNTIME = Path("usr/lib/setup-system")


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage_plugins(runtime: Path, wheels: Path) -> set[str]:
    catalog = runtime / "plugin_catalog"
    catalog.mkdir()
    installed: set[str] = set()
    for wheel in sorted(wheels.glob("*.whl")):
        distribution, _, _, _ = parse_wheel_filename(wheel.name)
        if distribution == "setup-system":
            continue
        shutil.copyfile(wheel, catalog / wheel.name)
        with ZipFile(wheel) as archive:
            entries = [
                item for item in archive.namelist() if item.endswith(".dist-info/entry_points.txt")
            ]
            if not entries:
                continue
            (entry,) = entries
            metadata = ConfigParser(interpolation=None)
            metadata.read_string(archive.read(entry).decode("utf-8"))
            if not metadata.has_section("setup_system.plugins"):
                continue
            for key, factory in metadata.items("setup_system.plugins"):
                if not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", key) or key in installed:
                    raise ValueError(f"Invalid or duplicate packaged plugin ID {key}")
                installed.add(key)
                module = factory.split(".", 1)[0].split(":", 1)[0]
                if not re.fullmatch(r"[a-z][a-z0-9_]*", module):
                    raise ValueError(f"Invalid entry-point module for {key}")
                for item in archive.infolist():
                    name = PurePosixPath(item.filename)
                    if name.parts[:2] != (module, "resources") or item.is_dir():
                        continue
                    if ".." in name.parts or stat.S_ISLNK(item.external_attr >> 16):
                        raise ValueError("A package resource has an unsafe wheel member")
                    target = runtime / "plugins" / key / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(item) as source, target.open("xb") as stream:
                        shutil.copyfileobj(source, stream)
    return installed


def stage(
    base: Path,
    wheels: Path,
    runtime_assets: Path,
    version: str,
    source: str,
) -> None:
    runtime = base / RUNTIME
    runtime.mkdir(parents=True)
    shutil.copytree(runtime_assets, runtime / "runtime")
    (runtime / "runtime/source").write_text(source + "\n", encoding="ascii")
    for arch in ("amd64", "arm64"):
        uv = runtime / "runtime/uv" / arch / "uv"
        if (uv.parent / "uv.sha256").read_text() != f"{sha(uv)}  uv\n":
            raise ValueError("Bundled uv differs from the verified release")
        environment = runtime / "runtime" / f"environment-{arch}.txt"
        expected = {sha(wheel) for wheel in (runtime / "runtime/wheelhouse" / arch).glob("*.whl")}
        rows = environment.read_text().splitlines()
        if not rows or {line.partition(" --hash=sha256:")[2] for line in rows} != expected:
            raise ValueError("The offline requirements and wheel inventory differ")
    shutil.copytree(RESOURCES, runtime, dirs_exist_ok=True)
    shutil.copyfile(PACKAGE / "executors.toml", runtime / "executors.toml")
    installed = stage_plugins(runtime, wheels)
    if not {"linux", "debian"} <= installed:
        raise ValueError("Native Debian installation requires the Linux and Debian wheels")
    for name, target in [
        ("setup-system.sh", "usr/bin/setup-system"),
        ("setup-system.conf", "usr/lib/tmpfiles.d/setup-system.conf"),
        ("setup-system.desktop", "usr/share/applications/setup-system.desktop"),
    ]:
        path = base / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(PACKAGE / name, path)
    (base / "usr/bin/setup-system").chmod(0o755)
    docs = base / "usr/share/doc/setup-system"
    docs.mkdir(parents=True)
    root = PACKAGE.parents[2]
    for src, dest in (
        ("LICENSE.md", "copyright"),
        ("THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md"),
        ("README.md", "README.md"),
    ):
        shutil.copyfile(root / src, docs / dest)
    shutil.copytree(root / "docs", docs / "docs")
    for plugin_docs in sorted(PACKAGE.parent.parent.glob("*/docs")):
        shutil.copytree(plugin_docs, docs / "plugins" / plugin_docs.parent.name / "docs")
    manual = base / "usr/share/man/man1/setup-system.1.gz"
    manual.parent.mkdir(parents=True)
    manual.write_bytes(gzip.compress((PACKAGE / "setup-system.1").read_bytes(), mtime=0))
    control = base / "DEBIAN"
    control.mkdir()
    description = (PACKAGE / "control").read_text()
    if Parser().parsestr(description)["Package"] != "setup-system":
        raise ValueError("Unexpected control identity")
    (control / "control").write_text(
        f"Version: {version}\nX-Setup-System-Source: {source}\n{description}"
    )
    for name in ("preinst", "prerm"):
        shutil.copyfile(PACKAGE / "guard.sh", control / name)
        (control / name).chmod(0o755)
    shutil.copyfile(PACKAGE / "postinst", control / "postinst")
    (control / "postinst").chmod(0o755)
    for path in base.rglob("*"):
        if path.is_dir():
            path.chmod(0o755)
        elif path.is_file() and path.parent != control:
            mode = (
                0o755
                if path.is_relative_to(runtime / "libexec")
                or path == base / "usr/bin/setup-system"
                or (path.name == "uv" and path.parent.parent == runtime / "runtime/uv")
                else 0o644
            )
            path.chmod(mode)
    with (control / "md5sums").open("w") as sums:
        for path in sorted(base.rglob("*")):
            if path.is_file() and not path.is_relative_to(control):
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(
                        stream, lambda: hashlib.md5(usedforsecurity=False)
                    ).hexdigest()
                sums.write(f"{digest}  {path.relative_to(base)}\n")


def main(
    wheels: Annotated[Path, typer.Option()],
    runtime_assets: Annotated[Path, typer.Option()],
    output: Annotated[Path, typer.Option()],
    version: Annotated[str, typer.Option()],
    source: Annotated[str, typer.Option()],
) -> None:
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}(?:\.dev[0-9]+)?", version):
        raise ValueError("Expected a stable or development package version")
    if not re.fullmatch(r"[a-f0-9]{40}", source):
        raise ValueError("Expected an exact Git source SHA")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary) / "package"
        stage(base, wheels, runtime_assets, version, source)
        subprocess.run(
            [
                "dpkg-deb",
                "--root-owner-group",
                "--build",
                str(base),
                str(output / f"setup-system_{version}_all.deb"),
            ],
            check=True,
        )


if __name__ == "__main__":
    typer.run(main)
