# Python tools

The extension installs Debian prerequisites and configures a private current uv environment for Ruff and basedpyright. See [plugin help](setup_system_plugin_python/help.md).

The toolchain package builds and validates the new tool environment before publishing it. Command wrappers point to the current environment. Existing unrelated command files and edited tool installations require manual review. [Toolchain package](toolchain/pyproject.toml).
