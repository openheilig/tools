#!/bin/sh
# Explicit user entry point, not an automatically spawned helper.
set -eu
if [ "$#" -lt 2 ]; then
    printf 'Usage: %s WORKSPACE PROFILE [OMP_ARGS...]\n' "$0" >&2
    exit 2
fi
ROOT=$(CDPATH= cd -- "$1" && pwd)
case "$2" in
    /*) PROFILE=$2 ;;
    *) PROFILE=$ROOT/$2 ;;
esac
shift 2
if [ ! -r "$PROFILE" ]; then
    printf '%s\n' "Missing OpenHeilig workflow profile: $PROFILE" >&2
    exit 1
fi
cd "$ROOT"
exec omp --no-title --config "$PROFILE" "$@"
