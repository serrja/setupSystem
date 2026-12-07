# Verification

`tests/conftest.py` provides isolated HOME and XDG paths for future tests. `make test` returns the ordinary pytest status. `make infrastructure-check` accepts exit 5 for an empty collection and returns other failures.

Use `make check`, `make build` and `make check-installed` for the local gate. Compatibility and offline Debian wheelhouse checks run in CI. Use temporary profiles for safe UI checks. Verify package maintenance, desktop session, physical devices and boot on a separately authorized Debian target.
