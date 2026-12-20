# shellcheck shell=sh
# Sourced by drive/, parity/ and live/ scripts. Resolve symlinks before walking up.
TOOLS=$(CDPATH='' cd -P -- "$(dirname -- "$0")/.." && pwd) || exit 1
ROOT=$(CDPATH='' cd -P -- "$TOOLS/../../.." && pwd) || exit 1
PORT="$ROOT/work/m001-oracle/engine"
[ "$TOOLS" = "$ROOT/work/m001-oracle/tools" ] && [ -d "$PORT" ] || {
    echo 'Use the integrated tools checkout.' >&2; exit 1;
}
if [ -n "${SACRED_PORT:-}" ] && [ "$(realpath -e -- "$SACRED_PORT")" != "$PORT" ]; then
    echo "Refusing non-integrated SACRED_PORT; use $PORT" >&2; exit 1
fi
"$ROOT/doctor" harness >&2 || exit 1
INSTALL=$(realpath -e -- "${SACRED_INSTALL:-$ROOT/install}") || exit 1
export SACRED_INSTALL="$INSTALL" SACRED_PORT="$PORT"
umask 077
OPENHEILIG_EVIDENCE="$ROOT/evidence/runs"
[ "$(realpath -m "$OPENHEILIG_EVIDENCE")" = "$OPENHEILIG_EVIDENCE" ] || exit 1
export OPENHEILIG_EVIDENCE
harness_scratch() {
    mkdir -p "$OPENHEILIG_EVIDENCE/harness" || exit 1
    [ ! -L "$OPENHEILIG_EVIDENCE/harness" ] || exit 1
    RUN=$(mktemp -d "$OPENHEILIG_EVIDENCE/harness/$(basename -- "$0").XXXXXXXX") || exit 1
    export TMPDIR="$RUN"
    export XDG_DATA_HOME="$RUN/data" XDG_CONFIG_HOME="$RUN/config" XDG_CACHE_HOME="$RUN/cache"
    printf 'Harness output: %s\n' "$RUN" >&2
}

require_native_release() {
    # A local permission check is not a launch card. Never consume a paused run.
    jq -e '.workflow_control | .native_launches_paused == false and .source_blocker_closed == true and .release != null' \
        "$ROOT/plans/milestone-0.0.1-audit/release-todos.json" >/dev/null || {
        echo 'Native launch paused: require reviewed blocker closure and qualified launch release.' >&2
        exit 1
    }
}

stop_owned() {
    # Never signal by process name. util-linux pins the follow-up signal to a pidfd.
    if kill -0 "$1" 2>/dev/null; then
        /usr/bin/kill --timeout 2000 KILL --signal TERM -- "$1" 2>/dev/null || :
    fi
    wait "$1" 2>/dev/null || :
}
