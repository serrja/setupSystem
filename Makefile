UV ?= uv
ARTIFACTS ?= dist
PYTHON ?= 3.14.7
RUN = $(UV) run --locked --all-packages

.PHONY: prepare run format lint hooks typecheck test infrastructure-check check build check-installed
prepare:
	$(UV) sync --locked --all-packages --python "$(PYTHON)"

run:
	$(RUN) setup-system

format:
	$(RUN) ruff format

lint: hooks

hooks:
	$(RUN) pre-commit run --all-files --config .pre-commit.yaml

typecheck:
	$(RUN) mypy

test:
	$(RUN) pytest

infrastructure-check:
	@$(RUN) pytest --collect-only; status=$$?; \
	if [ "$$status" -eq 5 ]; then echo "Pytest infrastructure loaded. No product tests collected."; \
	else exit "$$status"; fi

check: lint typecheck infrastructure-check

build:
	$(UV) build --all-packages --out-dir "$(ARTIFACTS)"

check-installed:
	@set -eu; \
	work=$$(mktemp -d); trap 'rm -rf -- "$$work"' EXIT; \
	wheels=$$(cd "$(ARTIFACTS)" && pwd); \
	$(UV) export --quiet --locked --all-packages --python "$(PYTHON)" --no-dev --no-emit-workspace --output-file "$$work/requirements.txt"; \
	$(UV) venv --python "$(PYTHON)" "$$work/environment"; \
	python="$$work/environment/bin/python"; \
	$(UV) pip sync --require-hashes --only-binary=:all: --python "$$python" "$$work/requirements.txt"; \
	set -- "$$wheels"/*.whl; test -f "$$1"; \
	$(UV) pip install --no-deps --no-index --python "$$python" "$$@"; \
	cd "$$work"; mkdir home; \
	HOME="$$work/home" "$$python" -I -B -m setup_system --version; \
	HOME="$$work/home" "$$python" -I -B -c 'from importlib.resources import files; from setup_system.sdk.processes import ProcessRunner; from setup_system.sdk.types import PathAbs; assert files("setup_system.ui").joinpath("app.tcss").is_file()'; \
	HOME="$$work/home" "$$python" -I -B -c 'from setup_system.infrastructure.discovery import discover_plugins, load_factory; plugins = discover_plugins(); assert plugins and len(plugins) == 19; assert [tuple(load_factory(plugin)[1].registry) for plugin in plugins if plugin.plugin_id == "chatgpt"] == [("install",)]; [load_factory(plugin) for plugin in plugins]'
