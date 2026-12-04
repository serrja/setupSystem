"""Build a sample workstation archive and verify its installed inputs in isolation."""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def verify_executor_records(package: Path) -> None:
    """Load the shipped descriptors with the installed native runtime, without calling a handler."""
    from importlib.metadata import EntryPoint

    from setup_system_sdk.contracts.native_execution import TrustedExecution
    from setup_system_sdk.runtime.worker import load_backend

    catalog = package / "usr/lib/setup-system/plugin_catalog"
    records = package / "etc/setup-system/executors"
    for path in sorted(records.glob("*.json")):
        trust = TrustedExecution.model_validate_json(path.read_bytes())
        _, manifest = load_backend(trust.plugin_id)
        document = (catalog / (trust.plugin_id + ".json")).read_bytes()
        if (
            manifest.entry_point != trust.definition
            or manifest.version != trust.version
            or hashlib.sha256(document).hexdigest() != trust.release_digest
            or path.stem != trust.plugin_id
        ):
            raise ValueError(f"Installed native executor differs from {path.name}")
        if trust.implementation:
            handler = EntryPoint(
                name=trust.plugin_id, value=trust.implementation.entry_point, group="native"
            ).load()
            if not callable(handler):
                raise ValueError(f"Native entry point in {path.name} is not callable")


def verify_locked_runtime(archive: Path, stage: Path) -> None:
    """Check the package-owned wheel closures with the bundled uv executable."""
    architecture = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
    if architecture is None:
        raise ValueError("The package runtime check needs a supported build architecture")
    package = stage / "installed"
    subprocess.run(["dpkg-deb", "--extract", str(archive), str(package)], check=True)
    assets = package / "usr/lib/setup-system/runtime"
    bundled_uv = assets / "uv" / architecture / "uv"
    discovery = ["uv", "python", "find", "--no-project", "3.13"]
    candidate = subprocess.run(discovery, capture_output=True, text=True)
    if candidate.returncode == 0:
        interpreter = candidate.stdout.strip()
    else:
        private = {**os.environ, "UV_PYTHON_INSTALL_DIR": str(stage / "interpreters")}
        subprocess.run(["uv", "python", "install", "--no-bin", "3.13"], env=private, check=True)
        interpreter = subprocess.check_output(discovery, text=True, env=private).strip()
    environment = {
        "HOME": str(stage),
        "TMPDIR": str(stage),
        "PATH": "/usr/bin:/bin",
        "UV_NO_CONFIG": "1",
        "UV_NO_CACHE": "1",
        "UV_PYTHON_DOWNLOADS": "never",
        "UV_NO_PROGRESS": "1",
    }
    wrapper = (package / "usr/bin/setup-system").read_text().splitlines()
    env_name = "SETUP_SYSTEM_NATIVE_EXECUTOR_DIRECTORY"
    record_directory = "/etc/setup-system/executors"
    if f"export {env_name}={record_directory}" not in wrapper:
        raise ValueError("The installed Debian wrapper does not select the packaged executor store")
    environment[env_name] = record_directory
    for role, imports in (
        (
            "host",
            "import setup_system, setup_system_sdk, sqlalchemy, alembic; "
            "from setup_system.configuration.settings import Settings; "
            f"assert str(Settings().native_executor_directory) == {record_directory!r}",
        ),
        (
            "native",
            "import ansible, pexpect; "
            "from setup_system_sdk.runtime.worker import load_backend; "
            "[load_backend(name) for name in "
            "('debian', 'greeter', 'plymouth', 'regional', 'snap')]",
        ),
    ):
        target = stage / "runtimes" / role
        subprocess.run(
            [
                str(bundled_uv),
                "venv",
                "--no-project",
                "--no-python-downloads",
                "--offline",
                "--python",
                interpreter,
                str(target),
            ],
            check=True,
            env=environment,
        )
        subprocess.run(
            [
                str(bundled_uv),
                "pip",
                "sync",
                str(assets / f"{role}-{architecture}.txt"),
                "--python",
                str(target / "bin/python"),
                "--offline",
                "--no-index",
                "--no-build",
                "--require-hashes",
                "--no-cache",
                "--find-links",
                str(assets / "wheelhouse" / architecture),
            ],
            check=True,
            env=environment,
        )
        subprocess.run(
            [str(bundled_uv), "pip", "check", "--python", str(target / "bin/python"), "--offline"],
            check=True,
            env=environment,
        )
        subprocess.run(
            [str(target / "bin/python"), "-I", "-B", "-c", imports],
            check=True,
            env=environment,
        )
        if role == "native":
            output = subprocess.check_output(
                [
                    str(target / "bin/python"),
                    "-I",
                    "-B",
                    "-m",
                    "setup_plugin_debian.adapters.platform_tool",
                    "boot",
                ],
                cwd=stage,
                env=environment,
                timeout=30,
            )
            boot = json.loads(output)
            if not isinstance(boot, str) or not re.fullmatch(r"[a-f0-9]{64}", boot):
                raise ValueError("The installed platform helper returned an invalid boot identity")
            subprocess.run(
                [
                    str(target / "bin/python"),
                    "-I",
                    "-B",
                    str(Path(__file__).resolve()),
                    "--verify-executors",
                    str(package),
                ],
                check=True,
                env=environment,
            )
        shutil.rmtree(target)
    catalog = package / "usr/lib/setup-system/plugin_catalog"
    for descriptor in sorted(catalog.glob("*.json")):
        releases = json.loads(descriptor.read_bytes())["releases"]
        # The catalog emits amd64 first and arm64 second, collapsing equal variants.
        selected = releases[0 if architecture == "amd64" else -1]
        plugin = selected["manifest"]["id"]
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", plugin):
            raise ValueError("Invalid package plugin identity")
        wheel_paths = []
        for wheel in selected["wheels"]:
            path = catalog / wheel["name"]
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != wheel["sha256"]:
                raise ValueError("Package plugin wheel differs from its release descriptor")
            wheel_paths.append(str(path))
        target = stage / "plugin-runtime"
        subprocess.run(
            [
                str(bundled_uv),
                "venv",
                "--clear",
                "--no-project",
                "--no-python-downloads",
                "--offline",
                "--python",
                interpreter,
                str(target),
            ],
            check=True,
            env=environment,
        )
        subprocess.run(
            [
                str(bundled_uv),
                "pip",
                "install",
                "--offline",
                "--no-index",
                "--no-build",
                "--no-deps",
                "--python",
                str(target / "bin/python"),
                *wheel_paths,
            ],
            check=True,
            env=environment,
        )
        subprocess.run(
            [str(bundled_uv), "pip", "check", "--python", str(target / "bin/python"), "--offline"],
            check=True,
            env=environment,
        )
        subprocess.run(
            [
                str(target / "bin/python"),
                "-I",
                "-B",
                "-c",
                "from setup_system_sdk.runtime.worker import load_backend; "
                f"load_backend({plugin!r})",
            ],
            check=True,
            env=environment,
        )
        shutil.rmtree(target)


def main() -> None:
    from verify_native import verify

    plugin = Path(__file__).resolve().parents[1]
    root = plugin.parents[1]
    with tempfile.TemporaryDirectory() as temporary:
        stage = Path(temporary)
        dist = stage / "wheels"
        subprocess.run(
            ["uv", "build", "--all-packages", "--wheel", "--out-dir", str(dist)],
            cwd=root,
            check=True,
        )
        (host,) = dist.glob("setup_system-*.whl")
        (sdk,) = dist.glob("setup_system_sdk-*.whl")
        catalog = stage / "catalog"
        subprocess.run(
            [
                "uv",
                "run",
                "--locked",
                "--package",
                "setup-system",
                "python",
                "-m",
                "plugins.debian.tooling.catalog",
                "--wheels",
                str(dist),
                "--host-wheel",
                str(host),
                "--output",
                str(catalog),
            ],
            cwd=root,
            check=True,
        )
        oid = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
        ).strip()
        output = stage / "archive"
        subprocess.run(
            [
                "make",
                "-f",
                "ci/package.mk",
                "package",
                f"HOST_WHEEL={host}",
                f"SDK_WHEEL={sdk}",
                "RELEASES=" + " ".join(str(path) for path in sorted(catalog.glob("*.json"))),
                f"RUNTIME_ASSETS={catalog / 'runtime'}",
                f"PACKAGE_DIR={output}",
                "VERSION=0~check",
            ],
            check=True,
            cwd=plugin,
            env={**os.environ, "SOURCE_DATE_EPOCH": "1"},
        )
        shutil.rmtree(catalog)
        shutil.rmtree(dist)
        (archive,) = output.glob("*.deb")
        verify(archive)
        verify_locked_runtime(archive, stage)
        source = subprocess.check_output(
            ["dpkg-deb", "-f", str(archive), "X-Setup-System-Source"], text=True
        ).strip()
        if source != oid:
            raise ValueError("The archive source differs from the checked revision")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--verify-executors":
        verify_executor_records(Path(sys.argv[2]))
    else:
        main()
