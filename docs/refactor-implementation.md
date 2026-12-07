# setupSystem implementation

The `setup-system` distribution exposes the Typer entry point, portable SDK, in-process runtime and Textual UI. An installation supplies its own plugins through standard wheel metadata. The host can start with an empty extension list.

## Components

| Component | Owner |
| --- | --- |
| App, user and plugin paths | `setup_system.sdk.paths.PathService` |
| Process environment and direct-child execution | `setup_system.sdk.environment.EnvironmentService` and `setup_system.sdk.processes.AsyncProcessRunner` |
| Definitions, current plans and results | `setup_system.sdk.plugins` |
| Settings source priority and stable env naming | `setup_system.sdk.settings.PluginSettings` |
| Metadata discovery, downloads, TOML and uv | `setup_system.infrastructure` |
| Authorization and permission requests | `setup_system.sdk.access`, with the Linux backend |
| APT package selection, native recipe validation and offline packaging | `plugins/debian` |
| Application startup and task lifetime | `setup_system.bootstrap` and `setup_system.runtime` |

The previous database and migrations, host ledger and history/recovery flows, retained worker environments, worker RPC, manifest generation and independent SDK distribution were removed. The root Docker tooling and Make fragments were removed. Docker workstation actions remain in their extension.

## Use the SDK

```python
from __future__ import annotations

import sys

from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.paths import PathService
from setup_system.sdk.processes import AsyncProcessRunner, ProcessRequest


async def show_runtime() -> str:
    snapshot = EnvironmentService.snapshot_current()
    user, app = PathService().resolve_current(snapshot)
    environment = EnvironmentService(snapshot, user).for_process()
    result = await AsyncProcessRunner().run(
        ProcessRequest(
            argv=(sys.executable, "--version"),
            cwd=user.home,
            env=environment,
            check=True,
        )
    )
    return f"{app.config_dir}: {result.stdout!r}"
```

The runner accepts explicit process environment mappings. `env={}` starts with an empty environment. Captured streams contain bytes, including `b""` for no received data. `None` indicates uncaptured output. A timeout or cancellation owns cleanup of the direct child and its streams. Inherited pipes retained by surviving descendants require a platform capability. Ordinary application execution uses Textual's event loop without nesting an event loop in the SDK.

Choice queries return `None` when no records match. For example, a consumer can call `await api.choices("cleanup", "candidates", query, {})`, show “No matches” for `None` and present the returned choices otherwise. Unknown providers raise errors. Selection validation uses the full catalog, and the UI retains already selected entries while filtering.

## Configure and connect a plugin

```dotenv
SETUP_SYSTEM_PLUGIN_GIT_NAME=Work Git
SETUP_SYSTEM_PLUGIN_GIT_TIMEOUT_SECONDS=45
SETUP_SYSTEM_PLUGIN_GIT_ENABLED=true
```

The plugin owns a Pydantic settings model, the definition factory, package metadata and optional installed help. Add a `setup_system.plugins` entry for the factory, build a wheel and install it in the chosen environment. For UI connection, provision the managed environment, download and review the wheel, then connect it with uv. Restart to load the installed entry point. See [plugin authoring](plugin_authoring.md) and [the UI workflow](textual_workflow.md).

## Follow an action

A user selects **Git → Install** and triggers Preview. Textual passes an `ActionRequest` to `ApplicationAPI`. The runtime validates Git's inputs and binds the enabled `system.packages` capability. Debian reads its protected Git catalog and requests an exact APT simulation through the process service. The UI displays the resulting planned resources.

On approval, the runtime revalidates the inputs, settings, provider and plan. Linux checks the invoking account and passes the typed live request to the packaged helper. The helper uses the desktop-independent native authorization path and validates the package closure again before APT changes it. Readback supplies the status displayed by Textual. APT mutations finish at their own process boundary. The UI can cancel an unanswered authorization prompt.

## Verify and release

Run the [development commands](development.md) to check styles, types, pytest infrastructure and artifacts. The [release guide](release_guide.md) covers the stable required check, exact-source shared provider and Debian companion.
