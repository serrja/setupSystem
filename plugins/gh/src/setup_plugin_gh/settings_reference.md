# ⚙️ GitHub CLI settings reference

Generated from the plugin's Pydantic settings and action inputs.

## 🧭 Action contracts

| Action ID | Inputs | Step and version | Execution | Verification | File rollback |
| --- | --- | --- | --- | --- | --- |
| `check` | `Inputs` | `check/2` | Preview via `ActionServices.plan` | Returned with preview | — |
| `status` | `Account` | `status/2` | Preview via `status_plan` | Returned with preview | — |
| `login` | `SignIn` | `login/2` | `login` | `verify_login` | — |
| `logout` | `Account` | `logout/2` | `logout` | `verify_logout` | — |
| `install` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `update` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |
| `uninstall` | `Inputs` | `packages/2` | Capability `system.packages` | Selected provider readback | — |

## ⚙️ Settings

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `enterprise_host` | Enter the exact GitHub Enterprise DNS hostname you intend to use. | `""` | `{"maxLength": 253, "pattern": "^$\|^([a-z0-9]([a-z0-9-]*[a-z0-9])?\\.)+[a-z]([a-z0-9-]*[a-z0-9])?$"}` |

## 🧩 Check Git

This operation has no editable parameters.

## 🧩 Account status

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `host` | Choose the hosting service for this account operation. | `"github.com"` | `{"maxLength": 253}` |
| `account` | Select the account whose session or resources this action will inspect. | `required` | `{"maxLength": 100, "minLength": 1, "pattern": "^[a-zA-Z0-9][a-zA-Z0-9_-]{0,99}$"}` |

## 🧩 Sign in

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `host` | Choose the hosting service for this account operation. | `"github.com"` | `{"maxLength": 253, "minLength": 1}` |
| `account` | Select the account whose session or resources this action will inspect. | `required` | `{"maxLength": 100, "minLength": 1, "pattern": "^[a-zA-Z0-9][a-zA-Z0-9_-]{0,99}$"}` |

## 🧩 Sign out

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `host` | Choose the hosting service for this account operation. | `"github.com"` | `{"maxLength": 253}` |
| `account` | Select the account whose session or resources this action will inspect. | `required` | `{"maxLength": 100, "minLength": 1, "pattern": "^[a-zA-Z0-9][a-zA-Z0-9_-]{0,99}$"}` |

## 🧩 Install

This operation has no editable parameters.

## 🧩 Update

This operation has no editable parameters.

## 🧩 Uninstall

This operation has no editable parameters.
