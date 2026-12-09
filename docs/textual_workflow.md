# Workstation workflow

Select an extension in the toolbar. Edit settings, review environment overrides and use Save settings to persist a draft. Help opens the installed guide. Select an action and fill in its inputs. Preview shows current facts and warnings. Review the confirmation before starting a change or answering the authorization prompt.

The toolbar displays the latest operation and its result while you switch extensions. Cancel operation appears for eligible operations. Escape closes a prompt. A protected transaction that has entered its system helper is allowed to finish.

## Connect a wheel

Use Add extension with a trusted HTTPS wheel URL. Supply its published SHA-256 when available. Review the downloaded filename and digest, confirm the Python package connection and restart. Use a fresh managed environment to update installed package versions. The system actions in the extension remain accessible through their own Preview and confirmation.

Provision a writable environment before connecting wheels in the UI. Use the same absolute data directory for provisioning and starting the app.

```sh
export SETUP_SYSTEM_DATA_DIR="$HOME/.local/share/setup-system"
export SETUP_SYSTEM_UV="$(command -v uv)"
uv venv "$SETUP_SYSTEM_DATA_DIR/python"
uv pip install --python "$SETUP_SYSTEM_DATA_DIR/python/bin/python" /absolute/path/setup_system-0.7.0.dev0-py3-none-any.whl
touch "$SETUP_SYSTEM_DATA_DIR/python/.setup-system-managed"
"$SETUP_SYSTEM_DATA_DIR/python/bin/python" -m setup_system
```

On Windows use `Scripts/python.exe` inside the environment. The Debian package supplies its own root-owned offline environment and its bundled extensions.

## Terminal and exit status

A handled form, download or action error opens a dialog. Use Tab or Shift+Tab to focus the diagnostic or close button, arrow keys and Page Up or Page Down to read the report, and Escape to dismiss it. The report contains the received diagnostic after known values, credential patterns and terminal controls are removed. A report can only redact secrets that the caller or sanitizer recognizes.

The table lists the host's defined status values. An ordinary Quit returns 0 even after a handled error. A cancelled operation returns an operation outcome. Subprocess exit status belongs to the subprocess result.

| Status | Meaning |
| ---: | --- |
| 0 | Success |
| 2 | Typer or Click usage error |
| 10 | Configuration |
| 11 | Input validation |
| 20 | Plugin discovery |
| 21 | Plugin loading |
| 22 | Provider selection |
| 30 | Download |
| 31 | Package connection |
| 40 | Plugin action |
| 41 | Authorization |
| 42 | Process execution |
| 50 | Settings storage |
| 60 | Terminal or UI |
| 70 | Internal error |
| 130 | Interruption |

The interactive UI requires a supported terminal. `--version` and `--help` work through redirects and pipes.

## Process exit status

An ordinary close or `--help`/`--version` returns 0. A fatal startup or runtime failure returns 1.
The CLI parser returns 2 for invalid arguments. A process SIGINT returns 130 after cleanup.
Cancelling an operation or authorization updates the operation result and leaves the UI open.
