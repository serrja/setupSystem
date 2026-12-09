"""Compose a single offline Python environment for each Debian architecture."""

from __future__ import annotations

import asyncio
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Annotated

import typer
from packaging.utils import parse_wheel_filename

from plugins.debian.tooling.uv_release import download, linux_release, unpack

ARCHITECTURES = {"amd64": "x86_64", "arm64": "aarch64"}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage_wheels(requirements: Path, folder: Path, arch: str) -> None:
    machine = ARCHITECTURES[arch]
    platforms = [f"manylinux_2_{version}_{machine}" for version in range(41, 16, -1)]
    platforms.extend((f"manylinux2014_{machine}", f"linux_{machine}"))
    arguments = [argument for platform in platforms for argument in ("--platform", platform)]
    subprocess.run(
        [
            sys.executable,
            "-Im",
            "pip",
            "--isolated",
            "download",
            "--disable-pip-version-check",
            "--require-hashes",
            "--no-deps",
            "--only-binary=:all:",
            "--implementation",
            "cp",
            "--python-version",
            "3.13",
            "--abi",
            "cp313",
            *arguments,
            "--dest",
            str(folder),
            "-r",
            str(requirements),
        ],
        check=True,
    )


def write_requirements(folder: Path, output: Path) -> None:
    selected = {}
    for wheel in sorted(folder.glob("*.whl")):
        name, version, _, _ = parse_wheel_filename(wheel.name)
        if name in selected:
            raise ValueError(f"Multiple binary wheels selected for {name}")
        selected[name] = f"{name}=={version} --hash=sha256:{digest(wheel)}"
    if (
        not {"setup-system", "setup-system-plugin-linux", "setup-system-plugin-debian"}
        <= selected.keys()
    ):
        raise ValueError("The offline environment requires the host, Linux and Debian plugins")
    output.write_text("\n".join(selected[key] for key in sorted(selected)) + "\n", encoding="utf-8")


async def install_uv(output: Path, arch: str) -> None:
    release = linux_release(ARCHITECTURES[arch])
    target = output / "uv" / arch
    target.mkdir(parents=True)
    artifact = await download(release)
    binary = unpack(release, artifact, target)
    (target / "uv.sha256").write_text(f"{digest(binary)}  uv\n", encoding="ascii")


def assemble(wheels: Path, host: Path, output: Path) -> None:
    if sys.version_info[:2] != (3, 13):
        raise ValueError("Compose Debian dependencies under CPython 3.13 on Linux")
    packages = [
        wheel
        for wheel in sorted(wheels.glob("*.whl"))
        if parse_wheel_filename(wheel.name)[0] != "setup-system"
    ]
    if not packages or parse_wheel_filename(host.name)[0] != "setup-system":
        raise ValueError("Provide the reviewed host and plugin wheels")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        requirements = Path(temporary) / "requirements.txt"
        subprocess.run(
            [
                "uv",
                "export",
                "--locked",
                "--all-packages",
                "--no-dev",
                "--no-emit-workspace",
                "--format",
                "requirements.txt",
                "--output-file",
                str(requirements),
            ],
            check=True,
        )
        for arch in ARCHITECTURES:
            folder = output / "wheelhouse" / arch
            folder.mkdir(parents=True)
            stage_wheels(requirements, folder, arch)
            for artifact in (host, *packages):
                shutil.copyfile(artifact, folder / artifact.name)
            write_requirements(folder, output / f"environment-{arch}.txt")
            asyncio.run(install_uv(output, arch))


def main(
    wheels: Annotated[Path, typer.Option()],
    host_wheel: Annotated[Path, typer.Option()],
    output: Annotated[Path, typer.Option()],
) -> None:
    assemble(wheels, host_wheel, output)


if __name__ == "__main__":
    typer.run(main)
