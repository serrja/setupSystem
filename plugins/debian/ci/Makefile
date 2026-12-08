UV ?= uv
.PHONY: check
check:
	$(UV) run --locked --package setup-system-plugin-debian ruff check src tooling packaging
	$(UV) run --locked --package setup-system-plugin-debian ansible-lint setup_system_plugin_debian/resources/*.yml
	$(UV) build --package setup-system-plugin-debian
