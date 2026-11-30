# 🧩 Python tools

Python tools is a workstation extension for setupSystem. [Actions and recovery](src/setup_plugin_python/help.md) · [Settings and inputs](src/setup_plugin_python/settings_reference.md)

The Python plugin uses the shared installer for managed tool generations and executable wrappers. [Shared installer package](toolchain/pyproject.toml)

## 🔄 Interrupted tool configuration

Configuration creates a durable claim for the plugin, source digest, executor, operation and private directory inode. The worker builds the venv at its final path and checks its executables before sealing it. Command wrappers read the active generation pointer, published after the wrappers. Prior generations remain available.

A failure before publication retains the incomplete tree under the toolchain's private `.creation` directory. Recovery checks the original public files and active pointer before offering the operation for retry. If the worker exited abruptly during the build, run this command with the Python interpreter of the retained Python plugin environment as the original user.

```sh
"$WORKER_PYTHON" -I -B -m setup_system_toolchain.creation "$SOURCE_SHA256" "$OPERATION"
"$WORKER_PYTHON" -I -B -m setup_system_toolchain.creation "$SOURCE_SHA256" "$OPERATION" --retain
```

The first command displays the creation claim. The second checks its identity and retains the unpublished directory, including any unrecognized files, for inspection. Return to **Recover operation** for readback and confirmation. A claim in the publishing phase requires review of the managed-file journal and current paths.
