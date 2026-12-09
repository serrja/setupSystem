UV ?= uv
.PHONY: check
check:
	$(UV) run --locked --package setup-system-plugin-debian ruff check setup_system_plugin_debian support tooling packaging
	$(UV) build --package setup-system-plugin-debian
