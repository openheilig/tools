#!/bin/sh
# Explicit user entry point, not an automatically spawned helper.
set -eu
WORKSPACE=$(/usr/bin/dirname -- "$(/usr/bin/realpath -- "$0")")
ROOT=$(CDPATH='' cd -- "$WORKSPACE/../../../.." && pwd)
PROFILE="$ROOT/.omp/main-workflow.json"
if [ "$#" -ge 2 ] && [ -d "$1" ]; then
    ROOT=$(CDPATH='' cd -- "$1" && pwd)
    case "$2" in
        /*) PROFILE=$2 ;;
        *) PROFILE=$ROOT/$2 ;;
    esac
    shift 2
fi
if [ ! -r "$PROFILE" ]; then
    printf '%s\n' "Missing OpenHeilig workflow profile: $PROFILE" >&2
    exit 1
fi
cd "$ROOT"
GRAFT_HOME=$(/usr/bin/dirname -- "$(/usr/bin/dirname -- "$ROOT")")/graft-gdscript
export PATH="$GRAFT_HOME/bin:$PATH" OPENHEILIG_PRIVATE="$ROOT"
/usr/bin/python3 -IB "$WORKSPACE/engine_guard.py" startup >&2
export SACRED_PORT="$ROOT/work/m001-oracle/engine"
export SACRED_INSTALL="${SACRED_INSTALL:-$ROOT/install}"
export OPENHEILIG_EVIDENCE="$ROOT/evidence/runs"
export TMPDIR="$ROOT/tmp"
exec omp --no-title --config "$PROFILE" "$@"
