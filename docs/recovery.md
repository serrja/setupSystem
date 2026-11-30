# 🔄 Recovery

Open **History** to identify an operation and **Recover operation** to request readback from its confirmed executor. An unanswered mutation keeps its reservations. A retry requires independent readback of its effects and confirmation of the remaining steps. When a tool installer proves that its public paths retain the exact approved before-state, the ledger archives that attempt before making the step available for review again.

For a completed file action that declares rollback, choose **Restore files**. The original executor checks the file journal against the publication digest in its execution receipt. Review the reversed changes and confirm the separate operation. Unchanged observed files keep their contents, permissions and inodes. A conflicting later edit blocks restoration. The recovery journal retains displaced files and verified backups.

## 🗝️ Retained runtime repair

The SDK 4 worker cannot execute an SDK 3 confirmation. If migration reports a retained operation, keep the source ledger, original host environment, worker generations, catalog pointers and managed-file journals together. Select the isolated host environment from the compatible installation and the SHA-256 fingerprint of that reviewed environment. The fingerprint uses the SDK generation fingerprint algorithm. Obtain the expected value from the trusted original installation or its verified backup.

```sh
setup-system repair-retained inspect --runtime "$OLD_HOST" --runtime-sha256 "$HOST_DIGEST" --operation "$OPERATION"
setup-system repair-retained resume --runtime "$OLD_HOST" --runtime-sha256 "$HOST_DIGEST" --operation "$OPERATION"
setup-system repair-retained reconcile --runtime "$OLD_HOST" --runtime-sha256 "$HOST_DIGEST" --operation "$OPERATION"
setup-system repair-retained rollback --runtime "$OLD_HOST" --runtime-sha256 "$HOST_DIGEST" --operation "$OPERATION"
```

Choose the method that corresponds to the reported evidence. Inspect requests readback. Resume can finish reviewed steps after readback. Reconcile asks the original recovery provider to validate older native evidence. Rollback prepares a separate plan from a retained file publication. Review the displayed resources and enter the original operation UUID to confirm a mutation. The bridge checks the host fingerprint, launches its isolated interpreter and delegates to the original host's worker selection, generation leases, authorization and confirmation checks.

For an older schema that needs the SDK 3 host's migration first, use `setup-system repair-retained migrate` with the same runtime and digest. A missing environment, mismatched fingerprint or missing execution evidence requires restoration from backup. The repair command requires an existing initialized ledger. If both ledger paths exist, set `SETUP_SYSTEM_DATABASE_URL` to the original. After resolving the reported operations, run `setup-system migrate`. [Database upgrades](database.md)

SDK 3 workers remain at their original absolute paths under the data directory in `v10/extensions`. The explicit migration verifies each retained generation seal, archives exact active, disabled and retained pointer bytes, and records the archive digest alongside the original store. Startup checks this evidence. Restore the archive and original workers together if their contents differ. SDK 4 activations use `v10/extensions-v4`. Review and confirm the current descriptor for each plugin you want to activate. An old active pointer does not grant approval to install a replacement.

## 🧰 Upgrade a plugin profile

When a release requires a different profile schema, ordinary queries and activation report the saved and required versions. Run `setup-system migrate-settings PLUGIN` to invoke the active release's declared converter. To migrate while activating a candidate release, use `setup-system migrate-settings PLUGIN --descriptor DESCRIPTOR --sha256 DIGEST` with an absolute local descriptor path or an approved HTTPS URL. The worker validates the converted profile before publication. The host checks its original revision, preserves the displaced TOML bytes in a private sibling backup and reads the result back. If settings publication fails after the release becomes active, inspect the report and run the active-release form again. A release without a converter for the source schema reports both versions and preserves the original profile.
