# Development

Use uv 0.12.15, Python 3.14.7 for the primary checks, and actionlint 1.7.12. Put actionlint on PATH and use the explicit pre-commit configuration filename.

```console
make prepare
uv run --locked pre-commit validate-config .pre-commit.yaml
uv run --locked pre-commit install --config .pre-commit.yaml
make check
make build
make check-installed
```

`make run` opens the UI with workspace plugins. `make format` formats Python. `make check-installed` uses temporary dependencies and the built wheel outside the checkout. Use a fresh artifact directory when there are wheels from earlier builds.

The quality job runs hooks, strict mypy and pytest infrastructure. Compatibility jobs install the host on Python 3.12 on Linux and Windows. Packaging builds workspace distributions and checks the Debian offline environment without running package maintainer scripts.

Use native Textual workers for read-only loads and modal waits. Manage confirmed tasks through the application API, render diagnostics in a scrollable widget and keep widget updates on the event loop. [Textual 6.12 worker documentation](https://github.com/Textualize/textual/blob/v6.12.0/docs/guide/workers.md).
