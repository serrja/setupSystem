# ⚙️ Python tools settings reference

Generated from the plugin's Pydantic settings and action inputs.

## 🧭 Action contracts

| Action ID | Inputs | Step and version | Execution | Verification | File rollback |
| --- | --- | --- | --- | --- | --- |
| `check` | `Inputs` | `check/2` | Preview via `Toolchain.plan_status` | Returned with preview | — |
| `install` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `update` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `configure` | `Inputs` | `configure/2` | `Toolchain.build_generation` | `Toolchain.observe_generation` | — |
| `uninstall` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `remove-tools` | `Inputs` | `remove-tools/2` | `Toolchain.execute_removal` | `Toolchain.observe_removal` | — |

## ⚙️ Settings

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `type_checker` | Add the Python language server and checker alongside Ruff. | `true` | `—` |

## 🧩 Check tool availability

This operation has no editable parameters.

## 🧩 Install Debian prerequisites

This operation has no editable parameters.

## 🧩 Update Debian prerequisites

This operation has no editable parameters.

## 🧩 Configure user tools

This operation has no editable parameters.

## 🧩 Remove owned Debian packages

This operation has no editable parameters.

## 🧩 Remove managed tool generations

This operation has no editable parameters.
