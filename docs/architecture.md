# 🏗️ Architecture

Textual calls application services composed by `bootstrap.runtime`. The host owns confirmation, the operation ledger, provider selection and generation leases. Its domain represents approvals, releases and state transitions. The application depends on narrow ports for the registry, release catalog, workers, protected executor, profile store, locks and repositories. Infrastructure supplies the concrete adapters. Plugin imports occur in the selected worker.

## 📦 Activate an extension

The catalog resolves a local bundle or an HTTPS release descriptor. The selected interpreter supplies its supported wheel tags and marker environment. The host verifies origin, hashes, archive structure, Python requirements and dependency closure before installing the reviewed wheels offline. It builds the environment at its final address, validates the worker definition and settings, seals the generation and publishes its active pointer. Previously retained generations continue to identify their exact executors. Activation makes plugin actions available. Installing the target application is a separate action. [Release format](plugin_trust.md)

## 🧭 Execute an action

Each worker method decodes its own request and reply. Action dispatch uses the registry built from the installed definition, with an explicit context for the current request. The host captures canonical approval bytes before confirmation and checks their digest before execution. It revalidates the plan, reserves its resources and runs each step outside the database transaction. The operation ledger uses short transactions and conditional transitions. Successful readback verifies the approved identities and effects. Uncertain execution retains reservations until reconciliation. [Database](database.md) · [Recovery](recovery.md)

## 🧰 SDK and plugin ownership

The SDK's `contracts` package owns requests, replies, plans, receipts, resources and failure reports. The `runtime` package binds actions and capabilities and runs worker sessions. `operations.files` implements planning, publication, readback and restoration of managed files. The `ports` package describes IO, receipt and provider interfaces. Concrete process, download and POSIX implementations live in `adapters`. Plugin configuration resolves through `configuration.settings`.

Read-only workers send transport heartbeats while a handler is busy. The host excludes them from user events and retains a separate total request deadline; an idle timeout report identifies the shorter period without protocol output. A delegated action obtains one reviewed provider step for preview, and native execution rechecks the approved package closure at the privilege boundary.

Each flat plugin distribution owns its action definition, settings, capabilities, resources and reference. Greeter owns desktop appearance support, Foot owns its terminal client, Debian owns the platform support and privileged executor, and Python owns its toolchain generation store. [Plugin authoring](plugin_authoring.md)

## 🔍 Failure presentation

A failure report carries its typed code, context, exception tree, stack and applicable process or HTTP details. The host stores sanitized output outside the installation generation. Worker replies and process output travel on separate channels. The protected native launcher returns a tagged failure report on its bounded machine channel; the host retains its sanitized terminal stream separately. The CLI renders the report on stderr. Textual shows the details immediately in a scrollable area, including multiline output and any reported loss of a log segment. A partial or unknown operation keeps its diagnostic and recovery information together.
