# Plugin authoring

A plugin wheel needs its own `pyproject.toml`, an importable package and an entry point in `setup_system.plugins`. Depend on a compatible version of `setup-system`. The host distribution includes the SDK.

```toml
[project.entry-points."setup_system.plugins"]
example = "setup_system_plugin_example:definition"
```

Expose a factory with the signature `definition(context: PluginContext | None = None) -> PluginDefinition`. The factory creates the definition and handlers without changing the system or calling external services. Declare stable action IDs, permission and provider requirements, and use Pydantic for inputs. The host derives forms from the same models. Provide `help.md` as a package resource and an `.env.example` for extension settings.

Use `setup_system.sdk.plugins` for definitions and action data, `setup_system.sdk.configuration` for settings, `setup_system.sdk.system` for capability requests, and `setup_system.sdk.access` for permissions and authorization. Ordinary user commands use the context's shared processes, paths and environment. Report unknown providers as errors. A successful empty collection query returns `None`.

See the [implementation walkthrough](refactor-implementation.md) for process and path usage and [configuration](configuration.md) for source precedence.
