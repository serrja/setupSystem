# 🧩 Using the configurator

Open `setup-system` in a terminal as the desktop user. The catalog shows reviewed releases and activated extensions. To install a workstation application, preview and confirm its installation action.

## 🧩 Plugin states and actions

**Available** means a release descriptor and its wheel catalog can be reviewed. **Activating** covers wheel loading, uv verification, environment creation and worker validation. **Active** means the extension generation passed validation and is selected. A provider-only extension shows its capabilities and active-provider status without empty Settings or action forms. An installed `.deb`, an active extension and an installed workstation application are separate facts.

When a bundled descriptor differs from an active extension, the catalog marks **update available** and its page offers **Review available update**. Review the descriptor digest and wheels before activation. The previous generation remains available for retained operations. Updating the Debian package does not silently replace the user's active Debian provider; review its available update before retrying actions that require `system.packages` or `system.platform`.

The authorization field names the native method declared by the installed executor. For `sudo`, enter the password requested for the account running setup-system; this is usually that account's login password, but sudo policy may require the root password. For `su`, enter the root account password. The prompt belongs to the confirmed operation and is not a plugin settings field.

A plugin page shows Settings only when it declares fields, Save only when a field can be edited, and Actions only when it declares actions. Accounts actions come from the same validated manifest. An unsupported control is absent. A temporarily blocked action remains visible with its missing capability and compatible provider candidates. Select and activate that provider explicitly before previewing again.

Read-only actions run without Apply. Manual actions show instructions for an official client. Mutations require Preview, a confirmed plan and Apply. A `NO_CHANGES` plan without steps has no Apply action. Operation progress remains bound to the runtime operation ID if you switch pages. Cancel requests use that ID and wait for the executor's safe boundary. [Architecture](architecture.md) · [Recovery](recovery.md)

## ⚠️ Errors and next steps

When an operation fails, the catalog or plugin page immediately displays its diagnostic report. Scroll the panel to read the cause chain, stack locations, command output and any recovery instructions. Text remains selectable. Progress updates preserve the current failure until you start another action. A command-line failure prints the same report on standard error and exits with a nonzero status.

A process report includes its cleaned arguments, working directory and exit status, signal or timeout when available. On failure it shows a bounded, sanitized excerpt and a cause summary before the complete retained output and stack. Installation and worker logs are drained concurrently into private files under the XDG state directory at `setup-system/diagnostics`. The renderer reads them automatically. Each stream has an 8 MiB disk quota. A storage error or exhausted quota appears alongside the retained output. Logs survive removal of a failed generation. The diagnostic ID identifies the corresponding entry in `failures.jsonl`.

| Code | Safe next step |
| --- | --- |
| `configuration_invalid` | Correct the indicated setting or start the app in an interactive terminal. |
| `database_needs_migration` | Review the private database, then run `setup-system migrate`. |
| `storage_unavailable` | Check the owner, permissions and free space of the private XDG state directory. |
| `download_failed` | Retry when the approved HTTPS release or bundled uv source is reachable. |
| `integrity_mismatch` | Review the release source and independently approved SHA-256. |
| `dependency_missing` | Activate a release with a complete reviewed plugin closure. |
| `activation_failed` | Review the reported activation stage and selected release. |
| `capability_missing` | Activate or enable the named compatible provider in the catalog. |
| `native_executor_missing`, `native_executor_version_mismatch` | Update the protected Debian package, then review the matching provider release in the catalog. |
| `process_failed`, `process_timeout` | Review the command, retained output and readback before retrying a mutation. |

An unknown outcome requires readback and recovery review before retrying. Worker validation checks the installed entry point, schemas and settings. Machine and boot acceptance require a separately authorized disposable Debian target. [Plugin trust](plugin_trust.md) · [Test environment](testing.md)
