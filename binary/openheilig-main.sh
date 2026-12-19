#!/bin/sh
# Explicit user entry point, not an automatically spawned helper.
set -eu
BINARY=$(dirname -- "$(realpath -- "$0")")
ROOT=$(CDPATH= cd -- "$BINARY/../../../.." && pwd)
PROFILE="$ROOT/.omp/main-workflow.json"
if [ ! -r "$PROFILE" ]; then
    printf '%s\n' "Missing OpenHeilig workflow profile: $PROFILE" >&2
    exit 1
fi
cd "$ROOT"
"$BINARY/engine_guard.py" startup >&2
export SACRED_PORT="$ROOT/tmp/m001-oracle/engine"
export SACRED_INSTALL="${SACRED_INSTALL:-$ROOT/install}"
exec omp --no-title --config "$PROFILE" "$@"
