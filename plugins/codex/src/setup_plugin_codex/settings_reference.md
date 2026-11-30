# ⚙️ Codex CLI settings reference

Generated from the plugin's Pydantic settings and action inputs.

## 🧭 Action contracts

| Action ID | Inputs | Step and version | Execution | Verification | File rollback |
| --- | --- | --- | --- | --- | --- |
| `check` | `Inputs` | `check/2` | Preview via `check` | Returned with preview | — |
| `install` | `Inputs` | `install/2` | `install` | `verify` | Restore reviewed changes |
| `update` | `Inputs` | `update/2` | `install` | `verify` | Restore reviewed changes |
| `configure` | `Project` | `configure/2` | `ClientFiles.execute` | `ClientFiles.verify` | Restore reviewed changes |
| `login` | `SignIn` | `login/2` | `login` | `verify_login` | — |
| `status` | `Inputs` | `status/2` | Preview via `status_plan` | Returned with preview | — |
| `logout` | `Inputs` | `logout/2` | `logout` | `verify_logout` | — |
| `mcp` | `Inputs` | `mcp/2` | Preview via `mcp` | Returned with preview | — |
| `skills` | `Inputs` | `skills/2` | Preview via `skills` | Returned with preview | — |
| `uninstall` | `Inputs` | `uninstall/2` | `remove` | `verify` | — |
| `configure-mcp` | `McpServer` | `configure-mcp/2` | `ClientFiles.execute` | `ClientFiles.verify` | Restore reviewed changes |

## ⚙️ Settings

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `permission` | Set Codex permissions or inherit the existing choice. | `"inherit"` | `{"enum": ["inherit", "read-only", "workspace-write", ":read-only", ":workspace"]}` |
| `approval` | Choose when the Codex client requests approval for commands. | `"inherit"` | `{"enum": ["inherit", "on-request"]}` |
| `model` | Select a model reported by the installed Codex client. | `null` | `—` |
| `effort` | Select a reasoning effort supported by the active model. | `null` | `—` |
| `instructions` | Include the selected, digest-verified engineering instructions. | `false` | `—` |

## 🧩 Check Codex

This operation has no editable parameters.

## 🧩 Install official CLI

This operation has no editable parameters.

## 🧩 Update official CLI

This operation has no editable parameters.

## 🧩 Configure client

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `project` | Leave empty for the current user's config. | `null` | `—` |

## 🧩 Sign in

This operation has no editable parameters.

## 🧩 Account status

This operation has no editable parameters.

## 🧩 Sign out

This operation has no editable parameters.

## 🧩 Manage MCP servers

This operation has no editable parameters.

## 🧩 Manage skills

This operation has no editable parameters.

## 🧩 Uninstall managed CLI

This operation has no editable parameters.

## 🧩 Register a reviewed HTTPS MCP server

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `project` | Leave empty for the current user's config. | `null` | `—` |
| `name` | Name the MCP server entry in the selected Codex configuration. | `required` | `{"maxLength": 64, "minLength": 1, "pattern": "^[a-z][a-z0-9_-]*$"}` |
| `url` | Enter the approved HTTPS endpoint for this MCP server. | `required` | `{"format": "uri", "maxLength": 2048, "minLength": 1}` |
| `enable` | Enable this server in the selected Codex configuration. | `false` | `—` |
