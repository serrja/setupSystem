# Configuration

The host resolves its current user's platform directories once at startup. Set absolute app roots with `SETUP_SYSTEM_CONFIG_DIR`, `SETUP_SYSTEM_DATA_DIR` and `SETUP_SYSTEM_CACHE_DIR`. The app stores a plugin's settings under `plugins/<id>/settings.toml` in the config directory. The managed Python environment lives under `python` in the data directory.

Plugin settings combine explicit overrides, process environment, the dotenv file selected by `SETUP_SYSTEM_PLUGIN_DOTENV`, saved TOML and model defaults, in that order. Textual identifies fields supplied by environment sources. Save updates the stored values and Reset settings explicitly replaces the saved document with defaults. Invalid saved settings block actions and stay available for correction. The UI displays validation diagnostics.

```dotenv
SETUP_SYSTEM_LOG_LEVEL=INFO
SETUP_SYSTEM_PLUGIN_GIT_NAME=Work Git
SETUP_SYSTEM_PLUGIN_GIT_ENABLED=true
SETUP_SYSTEM_PLUGIN_GIT_TIMEOUT_SECONDS=30
SETUP_SYSTEM_PLUGIN_DEBIAN_NAME=Debian
```

The prefix uses the stable entry-point ID, uppercased with hyphens replaced by underscores. Nested keys use `__`. `NAME` changes the label. Choose providers with `SETUP_SYSTEM_PROVIDERS`, a JSON object mapping capability IDs to installed plugin IDs. Use native dialogs for credentials and secret references.

See [the workflow](textual_workflow.md) for choosing, downloading and connecting extensions.
