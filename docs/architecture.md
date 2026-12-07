# Architecture

The wheel contains the host in `setup_system` and the public SDK in `setup_system.sdk`. See [the implementation walkthrough](refactor-implementation.md) for package boundaries and an example invocation.

- `bootstrap.py` composes paths, environment, process runner, metadata registry and external adapters.
- `runtime/` loads trusted installed entry points, resolves settings and capabilities, and owns the current confirmed operation.
- `ui/` uses Textual screens, forms, messages and workers through `ApplicationAPI`.
- `plugins/linux/` owns Linux identity, protected paths, authorized terminals and process groups.
- `plugins/debian/` owns Debian support policy, package catalogs, APT transactions and offline packaging.

The runtime refreshes action inputs, effective settings, provider selection, resource facts and permissions before execution. Native helpers revalidate package, account and recipe evidence at the privilege boundary. The process runner owns a direct child and its captured streams. Linux terminal or process-group capabilities own the special lifecycle for their calls.

Current execution state lives in memory. Preview can read live resources and query catalogs. Closing an extension page cancels its own workers while the application continues observing a confirmed operation.
