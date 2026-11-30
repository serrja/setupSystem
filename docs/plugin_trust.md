# 🔐 Plugin trust

The host validates release metadata, publisher origin and wheel digests before activation. Workers use isolated environments. Review the publisher and release digest before confirming activation. A user-level worker can exercise the permissions of its account.

A release descriptor is a JSON document with `format` set to `1` and a `releases` array. Each record contains a static `manifest` and an ordered `wheels` array. The first wheel supplies the plugin. Every wheel has a basename and SHA-256 digest. An optional `url` locates the wheel relative to the descriptor, or on an approved HTTPS origin. Local bundles resolve wheel paths inside the descriptor directory. Select the descriptor in the catalog or enter its HTTPS URL or absolute path in **Add**.

The host selects a compatible record for the interpreter that will create the worker. It checks each distribution's metadata, archive paths, Python requirement, dependency markers, requested extras and pinned versions before starting uv. Installation uses the reviewed files offline. The selected worker loads its definition and validates its settings before publication. The generation keeps the same absolute path throughout its lifetime so its installed commands retain valid shebangs.

The host records the release digest and the new directory's owner, device and inode before creating a worker. If activation is interrupted, retry the same reviewed descriptor. The host checks active, disabled and historical receipts before removing its unpublished files. A live installer keeps a lease until it exits. A different inode or pointer stops recovery and identifies the conflict. Older unrecorded directories need individual review.

Activation records its pending generation before running the environment builder. After an interrupted activation, review the same release digest and retry. The host checks the pending claim, directory identity, active pointer and retained pointers before reclaiming its unpublished files. A conflicting pointer or replaced directory blocks recovery and identifies the affected path.

A privileged handler requires an administrative execution record that matches its identity and release digest. The record specifies a protected launcher and resource digests. The installed launcher validates the approved handler and plan again. Only the authorization channel carries the secret.

## 🔐 Native fact providers

The installed executor record pins the provider distribution, version, release digest and contract version for each native handler that reads provider facts. Preview compares the selected generation against that record. The Debian launcher checks the installed action and catalog digest before revalidating the approved inputs. Update the installed executor package when its provider release differs.

The package owns the native handler allowlist, implementation entry point and resource hashes. For a package capability, the installed consumer catalog must match the approved consumer identity, version and release digest. Provision the matching protected executor package to resolve a missing executor or version mismatch. Historical executions use the explicit retained repair command. [Recovery](recovery.md)
