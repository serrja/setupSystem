.DEFAULT_GOAL := help
UV ?= uv
.PHONY: help prepare run migrate build plugins-check check ci
help:
	@printf '%s\n' 'make prepare  Prepare the host development environment' \
	  'make check    Run host and SDK checks' 'make build    Build host, SDK and plugin distributions' \
	  'make plugin-types    Type-check plugin sources' 'make plugins-check    Run package-owned checks'
prepare:
	$(UV) sync --locked --package setup-system $(if $(PLUGIN),--package setup-system-plugin-$(PLUGIN))
run:
	$(UV) run --locked setup-system
migrate:
	$(UV) run --locked setup-system migrate
.PHONY: metadata-check
metadata-check:
	$(UV) run --locked --all-packages python docker/plugin_reference.py
build: metadata-check
	$(UV) build --all-packages
.PHONY: plugin-types
PLUGIN_SOURCES := $(wildcard plugins/*/src plugins/*/*/src)
plugin-types:
	MYPYPATH=$$(printf '%s\n' $(PLUGIN_SOURCES) | paste -sd:) $(UV) run --locked --all-packages --all-groups mypy $(PLUGIN_SOURCES)
plugins-check:
	@set -e; for file in $(sort $(wildcard plugins/*/ci/Makefile)); do \
	  $(MAKE) -C "$${file%/ci/Makefile}" -f ci/Makefile check; done
include mk/quality.mk
.PHONY: check-installed
check-installed: build
	$(UV) run --locked python docker/installed_environment.py dist
ci: check check-installed plugin-types plugins-check
