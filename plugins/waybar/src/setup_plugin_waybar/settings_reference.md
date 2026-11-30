# ⚙️ Waybar settings reference

Generated from the plugin's Pydantic settings and action inputs.

## 🧭 Action contracts

| Action ID | Inputs | Step and version | Execution | Verification | File rollback |
| --- | --- | --- | --- | --- | --- |
| `check` | `Inputs` | `check/2` | Preview via `ActionServices.plan` | Returned with preview | — |
| `install` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `update` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `uninstall` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `configure` | `Inputs` | `configure/2` | `FilePublication.execute` | `FilePublication.verify` | Restore reviewed changes |

## ⚙️ Settings

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `compact` | Reduce the panel spacing and padding. | `true` | `—` |
| `opacity` | Set the opacity of the panel background. | `0.96` | `{"maximum": 1.0, "minimum": 0.75}` |
| `rounding` | Set the corner radius in pixels. | `12` | `{"maximum": 24, "minimum": 0}` |

## 🧩 Check program

This operation has no editable parameters.

## 🧩 Install

This operation has no editable parameters.

## 🧩 Update

This operation has no editable parameters.

## 🧩 Uninstall

This operation has no editable parameters.

## 🧩 Save configuration

This operation has no editable parameters.
