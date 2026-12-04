#!/bin/sh
# Explicit user entry point, not an automatically spawned helper.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../../.." && pwd)
PROFILE="$ROOT/.omp/main-workflow.json"
if [ ! -r "$PROFILE" ]; then
    printf '%s\n' "Missing OpenHeilig workflow profile: $PROFILE" >&2
    exit 1
fi
cd "$ROOT"
exec omp --no-title --config "$PROFILE" "$@"
