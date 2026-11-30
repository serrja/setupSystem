"""Regenerate trusted source manifests and offline field references in the build tree."""

import importlib
import importlib.util
import json
import sys
import tomllib
from pathlib import Path
from typing import Annotated

import typer
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from setup_system_sdk import PLUGIN_GROUP
from setup_system_sdk.contracts.common import Values
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.manifests import Manifest
from setup_system_sdk.runtime.registry import PluginDefinition


def reference(manifest: Manifest, definition: PluginDefinition) -> str:
    lines = [
        "# ⚙️ " + manifest.name + " settings reference",
        "",
        "Generated from the plugin's Pydantic settings and action inputs.",
        "",
    ]
    if manifest.actions:
        lines.extend(
            [
                "## 🧭 Action contracts",
                "",
                "| Action ID | Inputs | Step and version | Execution | "
                "Verification | File rollback |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for action in manifest.actions:
            binding = definition.registry[action.id]
            if action.mode in {ActionMode.READ_ONLY, ActionMode.MANUAL}:
                execution = f"Preview via `{binding.planner.__qualname__}`"
                observation = "Returned with preview"
            elif action.delegate:
                execution = f"Capability `{action.delegate}`"
                observation = "Selected provider readback"
            else:
                execution = (
                    f"`{binding.executor.__qualname__}`"
                    if binding.executor
                    else "Protected native executor"
                )
                observation = f"`{(binding.step_readback or binding.observe).__qualname__}`"
            rollback = "Restore reviewed changes" if action.supports_rollback else "—"
            lines.append(
                f"| `{action.id}` | `{binding.schema.__name__}` | "
                f"`{action.step_key}/{action.contract_version}` | "
                f"{execution} | {observation} | {rollback} |"
            )
        lines.append("")
    if manifest.provides:
        lines.extend(["## 🔌 Provided capabilities", ""])
        for capability in manifest.provides:
            provider = definition.capabilities[capability.id].handler
            lines.append(
                f"- `{capability.id}/{capability.version}` uses `{type(provider).__name__}` "
                f"and validates `{provider.request_model.__name__}`."
            )
        lines.append("")
    for name, schema in [
        ("Settings", manifest.settings_schema),
        *((action.label, manifest.input_schemas[action.id]) for action in manifest.actions),
    ]:
        lines.extend([("## ⚙️ " if name == "Settings" else "## 🧩 ") + name, ""])
        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            raise ValueError("Expected object properties")
        if not properties:
            lines.extend(["This operation has no editable parameters.", ""])
            continue
        lines.extend(
            ["| Field | Description | Default | Constraints |", "| --- | --- | --- | --- |"]
        )
        for key, field in properties.items():
            if not isinstance(field, dict):
                raise ValueError("Unknown field description")
            detail = (
                str(field.get("description", field.get("title", key)))
                .replace("|", r"\|")
                .replace("\n", " ")
            )
            constraints = {
                k: v
                for k, v in field.items()
                if k
                in (
                    "format",
                    "enum",
                    "minimum",
                    "maximum",
                    "pattern",
                    "minLength",
                    "maxLength",
                    "minItems",
                    "maxItems",
                    "$ref",
                )
            }
            default = (
                json.dumps(field["default"], ensure_ascii=False)
                if "default" in field
                else "required"
            )
            limits = (
                json.dumps(constraints, ensure_ascii=False).replace("|", r"\|")
                if constraints
                else "—"
            )
            lines.append(f"| `{key}` | {detail} | `{default}` | `{limits}` |")
        lines.append("")
    return "\n".join(lines)


def update(project: Path, write: bool) -> list[Path]:
    package_metadata = tomllib.loads(project.read_text())
    metadata = package_metadata["project"]
    entries = metadata["entry-points"][PLUGIN_GROUP]
    ((plugin, entry),) = entries.items()
    module, _, name = entry.partition(":")
    package = module.split(".")[0]
    folder = project.parent / "src" / package
    spec = importlib.util.spec_from_file_location(
        package, folder / "__init__.py", submodule_search_locations=[str(folder)]
    )
    if not spec or not spec.loader:
        raise ValueError("Cannot load the reviewed source model")
    imported = importlib.util.module_from_spec(spec)
    sys.modules[package] = imported
    spec.loader.exec_module(imported)
    factory = getattr(importlib.import_module(module), name)
    strategy = factory()
    if not isinstance(strategy, PluginDefinition):
        raise ValueError("The entry point must provide a PluginDefinition")
    path = folder / "manifest.json"
    requirements = [Requirement(dep) for dep in metadata["dependencies"]]
    (sdk,) = [dep for dep in requirements if canonicalize_name(dep.name) == "setup-system-sdk"]
    data: Values = package_metadata["tool"]["setup-system"]["manifest"].copy()
    data.update(strategy.contract())
    data.update(
        id=plugin,
        entry_point=entry,
        revision=2,
        sdk=str(sdk.specifier),
        version=metadata["version"],
    )
    manifest = Manifest.model_validate(data)
    files = {
        path: json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        folder / "settings_reference.md": reference(manifest, strategy),
    }
    changed = []
    for file, content in files.items():
        if not file.exists() or file.read_text() != content:
            changed.append(file)
            if write:
                file.write_text(content)
    return changed


def main(
    projects: Annotated[list[Path] | None, typer.Argument()] = None,
    write: Annotated[bool, typer.Option("--write")] = False,
) -> None:
    paths = projects or sorted(
        (Path(__file__).resolve().parents[1] / "plugins").glob("*/pyproject.toml")
    )
    changed = [file for project in paths for file in update(project, write)]
    if changed and not write:
        raise SystemExit("Stale generated metadata: " + ", ".join(str(p) for p in changed))


if __name__ == "__main__":
    typer.run(main)
