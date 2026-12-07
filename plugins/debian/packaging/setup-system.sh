#!/bin/sh
SETUP_SYSTEM_UV=/usr/lib/setup-system/runtime/uv/$(dpkg --print-architecture)/uv
export SETUP_SYSTEM_UV
exec /var/lib/setup-system/python/bin/python -I -B -m setup_system "$@"
