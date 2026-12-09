# setupSystem architecture

The `setup-system` distribution includes the Typer CLI, SDK, runtime and Textual UI. An installation supplies extensions through the `setup_system.plugins` entry-point group. An installation with only the host can start the UI and manage its own settings.

## Boundaries

| Responsibility | Owner |
| --- | --- |
| Application API, extension definitions, operation DTOs and validated types | `setup_system.sdk` |
| Setup and lifetime of the HTTP client, subprocess runner and runtime | `setup_system.bootstrap` |
| Direct-child asyncio execution and bridge for synchronous extension libraries | `setup_system.infrastructure.processes` |
| Metadata discovery, factory loading, settings persistence, wheel transfer and uv | `setup_system.infrastructure` |
| Capability selection, preview, approval and operation lifetime | `setup_system.runtime` |
| Keyboard commands, form editors and diagnostic dialogs | `setup_system.ui` |
| Account directory and environment policy, APT and Debian packaging | `plugins/debian` |
| POSIX authorization and native process mechanics | `plugins/linux` |

Discovery reads distribution metadata. The loader imports a factory only after that step. Registry lookup uses stable IDs independently of display names. An explicit provider selection is required when multiple providers offer the same capability.

## Subprocess contract

```python
from __future__ import annotations

import sys
from pathlib import Path

from setup_system.sdk.processes import ProcessRequest, ProcessRunner


async def show_runtime(runner: ProcessRunner, folder: Path) -> bytes | None:
    result = await runner.run(
        ProcessRequest(
            argv=(sys.executable, "--version"),
            cwd=folder,
            env={},
            check=True,
        )
    )
    return result.stdout
```

The application supplies the runner to extension handlers. `env={}` starts with an empty environment. `env=None` inherits the parent environment. Captured streams contain bytes, including `b""` for an empty stream. `None` indicates uncaptured output. Cancellation and timeout clean up the direct child and its streams. Inherited pipes retained by surviving descendants require a platform capability.

`PathAbs` is available from `setup_system.sdk.types`. It validates the native path's absolute form without filesystem access. Platform providers supply account facts and interpret environment variables outside the SDK.

## Settings and editors

```dotenv
SETUP_SYSTEM_PLUGIN_CHATGPT_ENABLED=true
SETUP_SYSTEM_PLUGIN_CHATGPT_TIMEOUT_SECONDS=45
SETUP_SYSTEM_DOWNLOAD_TIMEOUT_SECONDS=60
SETUP_SYSTEM_PACKAGE_UV_VERSION_SPECIFIER="==0.12.15"
```

Explicit action overrides take precedence over process environment and the selected dotenv document. The settings editor shows environment overrides, checks the document revision before saving, and can remove this extension’s keys after confirmation.

Field specifications come from Pydantic field metadata. Editors handle text, absolute paths, numbers, booleans, enum and literal values, optional values, nested records, lists, and the secret-reference field. The model validates submitted values. Choice providers use opaque identifiers and return `None` for no matches. The UI shows successive pages of the received suggestions and retains the prior selection.

## Follow an operation

Selecting **ChatGPT → Install → Preview** builds an `ActionRequest`. The runtime loads settings, resolves the declared package capability, and asks the selected provider for a typed package plan. The provider verifies source policy, versions and package digests. A model or provider failure becomes a redacted report in a keyboard-scrollable modal.

A confirmed mutation rechecks settings, eligibility and the reviewed plan. An APT step delegates to the selected provider and checks the package closure again at the native authorization boundary. The runtime keeps the operation alive during navigation. Cancellation is available for eligible work and may leave partial system changes.

## Connect a wheel

The transfer checks the filename, source and every redirect, limits received bytes, and verifies the requested digest. It retries eligible HTTP and transport failures within the configured attempt count, including the first attempt. The writer streams through aiofiles in an operation-owned directory and publishes only a completed wheel. uv checks the current environment and its installed-version constraints before mutation. Restart to load the extension.

See [the UI workflow](textual_workflow.md), [plugin authoring](plugin_authoring.md) and [development commands](development.md).
