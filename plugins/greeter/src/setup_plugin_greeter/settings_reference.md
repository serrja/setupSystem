# ⚙️ Greeter settings reference

Generated from the plugin's Pydantic settings and action inputs.

## 🧭 Action contracts

| Action ID | Inputs | Step and version | Execution | Verification | File rollback |
| --- | --- | --- | --- | --- | --- |
| `check` | `Inputs` | `check/2` | Preview via `PluginActions.plan` | Returned with preview | — |
| `install` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `update` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `uninstall` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `activate-login` | `Inputs` | `activate-login/2` | Protected native executor | `PluginActions.observe_login` | — |

## ⚙️ Settings

This operation has no editable parameters.

## 🧩 Check program

This operation has no editable parameters.

## 🧩 Install

This operation has no editable parameters.

## 🧩 Update

This operation has no editable parameters.

## 🧩 Uninstall

This operation has no editable parameters.

## 🧩 Activate graphical login

This operation has no editable parameters.
