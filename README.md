# setupSystem

Configure workstation tools through a Textual interface. Select an installed extension, review settings and preview actions before applying changes.

## Install on Debian

Debian 13 on amd64 or arm64 can use the offline package. It includes the host, its SDK, the platform plugins and the workstation extensions. The verified loader and package instructions are in the [Debian installation guide](plugins/debian/docs/install.md).

## Start the application

```console
setup-system --version
setup-system --help
setup-system
```

The same host runs without the Debian extensions. System actions depend on installed providers. See [configuration](docs/configuration.md) and [extending the application](docs/plugin_authoring.md).

## Develop

Use uv 0.12.15. Run `make prepare` and `make run` from a checkout. See the [development guide](docs/development.md), [architecture](docs/architecture.md) and [release guide](docs/release_guide.md).
