# 🧩 Plugin authoring

Keep each distribution under `plugins/<name>`. Its packaging metadata owns the distribution name and version. The key in `[project.entry-points."setup_system.plugins"]` is the stable plugin ID. The entry point names a factory accepting a worker context. Static display metadata supplies the human-readable name. Package `manifest.json`, `help.md`, `settings_reference.md` and the plugin resources with the import package.

## 🧭 Register an action

Build a `PluginDefinition` in the factory. Each `ActionDefinition` binds its ID, input model, permissions, mode, requirements, step key and contract version to the functions that plan, execute and verify it. The optional `step_readback` handles a distinct receipt contract. For typed local callbacks, `runtime.bindings.local_action` validates the settings and inputs and passes them with the request context in an `ActionCall`. A manual action returns instructions during preview. A read-only action performs its inspection during preview.

Foot's configuration action binds `FilePublication.plan`, `FilePublication.execute` and `FilePublication.verify` to its renderer and declares file rollback. Preview records every observed path. The publication receipt records the changed paths and binds them to their before and after fingerprints. The worker checks the receipt before preparing a separate restoration plan. [Foot definition](../plugins/foot/src/setup_plugin_foot/definition.py) · [Foot action reference](../plugins/foot/src/setup_plugin_foot/settings_reference.md)

A provider registers its request model, capability version and implementation in the same definition. A delegated action declares its capability and compatible versions. The broker selects the executor and returns a step bound to its generation, handler, resources and contract. Recheck the resource identities during readback. Use a plugin-owned model to validate a custom step payload. Keep application installation, provider delegation and extension activation distinct in labels and results.

## 🔄 Worker context

The host reads the static manifest. Code execution starts in the selected worker environment. Use the explicit context for operation identity, holdings, provider calls and process grants. Async code uses the process and download ports. A synchronous platform library running on the bounded worker thread can use the context's IO adapter. The worker entry point owns the event loop.

A native action also needs a compatible, package-owned executor record and declared handler. A mismatched protected implementation blocks preview or execution with the required release identity. Scheduled system transactions stop at their declared safe boundary and reconcile uncertain outcomes by readback. [Native trust](plugin_trust.md)

## 📦 Generate and check artifacts

Run the generator in the trusted build environment when definitions, schemas or packaging metadata change.

```sh
uv run --locked --all-packages python docker/plugin_reference.py --write
make metadata-check
make plugin-types
uv build --package setup-system-plugin-foot
```

The generated reference lists the registered execution, verification and rollback behavior for each action. The build checks the committed files against the definitions. Installed worker validation compares its implementation, schemas and settings against the reviewed manifest. Each plugin owns its native acceptance checks. [Test environment](testing.md)

## 🧰 Profile schema upgrades

Bump the settings model's `schema_version` when stored profile semantics change. Register each supported source version in `PluginSettings.upgrades`. The callable receives the old JSON values and returns values for the current schema. Preserve explicit user choices and credential references. The upgrade worker validates the returned values before the host backs up and publishes the revision. Ordinary activation reports an incompatible profile until the operator requests conversion. [Profile recovery](recovery.md)
