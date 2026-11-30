# ⚙️ Zsh settings reference

Generated from the plugin's Pydantic settings and action inputs.

## 🧭 Action contracts

| Action ID | Inputs | Step and version | Execution | Verification | File rollback |
| --- | --- | --- | --- | --- | --- |
| `check` | `Inputs` | `check/2` | Preview via `ActionServices.plan` | Returned with preview | — |
| `install` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `update` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `uninstall` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `configure` | `Inputs` | `configure/2` | `PluginActions.execute_configuration` | `PluginActions.observe_configuration` | — |
| `verify-startup` | `Startup` | `verify-startup/2` | Preview via `PluginActions.plan_startup` | Returned with preview | — |

## ⚙️ Settings

This operation has no editable parameters.

## 🧩 Check Zsh

This operation has no editable parameters.

## 🧩 Install Zsh

This operation has no editable parameters.

## 🧩 Update Zsh

This operation has no editable parameters.

## 🧩 Uninstall Zsh

This operation has no editable parameters.

## 🧩 Configure Zsh

This operation has no editable parameters.

## 🧩 Verify Zsh startup modes

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `flags` | Native startup modes to verify in an isolated home. | `["-c", "-ic", "-lic"]` | `{"maxItems": 3, "minItems": 1}` |
| `environment` | Terminal settings for this check. | `[]` | `{"maxItems": 1}` |
