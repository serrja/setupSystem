# ⚙️ Snap settings reference

Generated from the plugin's Pydantic settings and action inputs.

## 🧭 Action contracts

| Action ID | Inputs | Step and version | Execution | Verification | File rollback |
| --- | --- | --- | --- | --- | --- |
| `install` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `update` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `uninstall` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `check` | `Inputs` | `check/2` | Preview via `PluginActions.plan` | Returned with preview | — |
| `list-installed` | `Inputs` | `list-installed/2` | Preview via `PluginActions.plan` | Returned with preview | — |
| `start-system-service` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `install-apps` | `Selection` | `install-apps/2` | Protected native executor | `PluginActions.observe_apps` | — |
| `update-apps` | `Selection` | `update-apps/2` | Protected native executor | `PluginActions.observe_apps` | — |
| `remove-apps` | `Selection` | `remove-apps/2` | Protected native executor | `PluginActions.observe_apps` | — |
| `check-apps` | `Selection` | `check-apps/2` | Preview via `PluginActions.preview_apps` | Returned with preview | — |

## ⚙️ Settings

This operation has no editable parameters.

## 🧩 Install snapd

This operation has no editable parameters.

## 🧩 Update snapd

This operation has no editable parameters.

## 🧩 Remove snapd

This operation has no editable parameters.

## 🧩 Check Snap runtime

This operation has no editable parameters.

## 🧩 List installed revisions

This operation has no editable parameters.

## 🧩 Start Snap service

This operation has no editable parameters.

## 🧩 Install applications

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `applications` | Select one or more approved applications from the Snap Store catalog. | `required` | `{"maxItems": 24, "minItems": 1}` |

## 🧩 Update applications

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `applications` | Select one or more approved applications from the Snap Store catalog. | `required` | `{"maxItems": 24, "minItems": 1}` |

## 🧩 Remove applications

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `applications` | Select one or more approved applications from the Snap Store catalog. | `required` | `{"maxItems": 24, "minItems": 1}` |

## 🧩 Check applications

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `applications` | Select one or more approved applications from the Snap Store catalog. | `required` | `{"maxItems": 24, "minItems": 1}` |
