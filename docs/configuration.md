# Configuration

Copy the example into a private file, adjust the absolute paths for your account, and select it
explicitly at startup.

```sh
cp .env.example /path/to/setup-system.env
setup-system --env-file /path/to/setup-system.env
```

You can also set `SETUP_SYSTEM_ENV_FILE` to an absolute path. The command-line option takes
precedence over that pointer. With no file selected, setup-system reads process environment
settings and disables the file editor. Help and version are available before configuration.

Settings resolve in this order.

1. An explicit override on the current action request
2. Process environment
3. The selected dotenv document

Host keys start with `SETUP_SYSTEM_`. Plugin keys start with
`SETUP_SYSTEM_PLUGIN_<ENTRY_POINT_ID>_`, using uppercase and replacing hyphens with underscores.
Nested fields use `__`. `SETUP_SYSTEM_PROVIDERS` is a JSON object mapping capability IDs to
extension IDs. An override of `NAME` changes the display label. Required settings are reported by
their environment key. An installation without platform services requires explicit
`SETUP_SYSTEM_CONFIG_DIR`, `SETUP_SYSTEM_DATA_DIR` and `SETUP_SYSTEM_CACHE_DIR`.

The parser reads UTF-8 dotenv and treats dollars and backslashes as literal data. Quote values
with spaces or comment characters. Use JSON for lists and records, `true` and `false` for
booleans, and `null` for an explicitly empty nullable field. Use `''` for an empty string.
Duplicate keys are rejected case-insensitively. Unknown keys in the active settings namespace
produce a configuration error. Other owners' keys are preserved.

Textual shows process environment overrides and their effective values. Save updates edited
keys in the selected file. Reset asks for confirmation before removing this extension's own
keys. Both edits check the document revision and refuse to overwrite a stale view. The parent
directory must already exist and be writable. Process overrides take precedence after Save.
Action inputs such as package selections and destination files apply to the current request.

Move settings from an older deployment explicitly. Copy the desired values from the previous
`settings.toml` into their documented dotenv keys, checking names and types against the example.
The old files remain on disk. Managed applications such as Codex still use their native
configuration formats.

Debian helpers use the administrator-provisioned `/etc/setup-system/runtime.env`. The directory
and document must be root-owned and non-writable by other accounts. This profile should contain
the process, download and provider-specific requirements of the installed deployment. See
[Debian native operations](../plugins/debian/docs/linux.md) and the [Textual workflow](textual_workflow.md).
