# 🗄️ Database

The host opens one local SQLite ledger. Its tables retain confirmations, step receipts, holdings, reservations, dependency edges and readback evidence. First use initializes an empty ledger. A recognized historical path or schema requires an explicit upgrade.

## 🔄 Schema and settings upgrade

Close running instances and run the upgrade as the account that owns the data.

```sh
setup-system migrate
```

Migration takes an exclusive schema lease, backs up the database, checks referential integrity and verifies the resulting schema. A running host holds a shared lease. Worker execution and user confirmation take place outside database transactions.

The default database is `$XDG_STATE_HOME/setup-system/v10/state.sqlite3`. Migration copies a historical `resources.sqlite3` into this location and retains the source and a SQLite backup. A migration record binds the source database and its durable SQLite sidecars to their SHA-256 fingerprint. Opening the relocated ledger verifies that fingerprint and leases the original while the host runs. Two independent ledgers or a later edit to the original require an explicit selection with `SETUP_SYSTEM_DATABASE_URL`.

Migration also imports historical `plugins/<plugin>/<profile>.toml` settings into the profile's current directory. It checks TOML before publishing, verifies the bytes and keeps the original under a unique backup name. Different documents at both locations require the owner's review.

## 🔐 Historical approvals

Revision `1400cafe0001` records SHA-256 hashes of the archived snapshot, reconciliation, recovery and step receipt bytes. It preserves their stored text, the original executor identities and the previous Alembic revisions. An archived confirmation does not receive a new approval digest.

The upgrade checks outstanding operations, reservations, restorations and retained recovery receipts before switching contracts. It reports the affected operation IDs and release identities. Finish the historical work with its pinned environment while the source database still has its original schema. [Retained runtime repair](recovery.md)
