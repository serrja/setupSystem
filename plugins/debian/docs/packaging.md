# Debian packaging

The Debian release consumes the attested host wheel and workspace plugin wheels from the same source event. The catalog tooling exports locked non-workspace dependencies using uv, downloads compatible hashed wheels for both architectures with pip, and includes the verified uv binaries. Debian's postinst prepares one package-owned environment from the offline wheelhouse.

Build artifacts and inspect them without installing the system package. The commands require CPython 3.13, uv 0.12.15 and `dpkg-deb`.

```sh
uv build --all-packages
uv run --locked --all-packages --python 3.13 python -m plugins.debian.tooling.catalog \
  --wheels dist --host-wheel dist/setup_system-0.7.0.dev0-py3-none-any.whl --output /tmp/setup-runtime
uv run --locked --all-packages --python 3.13 python plugins/debian/packaging/build.py \
  --source "$(git rev-parse HEAD)" --version 0.7.0.dev0 --output dist \
  --wheels dist --runtime-assets /tmp/setup-runtime
uv run --locked --all-packages --python 3.13 python -m plugins.debian.tooling.check_package \
  dist/setup-system_0.7.0.dev0_all.deb
```
