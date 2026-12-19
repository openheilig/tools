# shellcheck shell=sh
# Sourced by drive/, parity/ and live/ scripts. Resolve symlinks before walking up.
TOOLS=$(CDPATH='' cd -P -- "$(dirname -- "$0")/.." && pwd) || exit 1
ROOT=$(CDPATH='' cd -P -- "$TOOLS/../../.." && pwd) || exit 1
PORT="$ROOT/tmp/m001-oracle/engine"
[ "$TOOLS" = "$ROOT/tmp/m001-oracle/tools" ] && [ -d "$PORT" ] || {
    echo 'Use the integrated tools checkout.' >&2; exit 1;
}
if [ -n "${SACRED_PORT:-}" ] && [ "$(realpath -e -- "$SACRED_PORT")" != "$PORT" ]; then
    echo "Refusing non-integrated SACRED_PORT; use $PORT" >&2; exit 1
fi
"$ROOT/doctor" harness >&2 || exit 1
INSTALL=$(realpath -e -- "${SACRED_INSTALL:-$ROOT/install}") || exit 1
export SACRED_INSTALL="$INSTALL" SACRED_PORT="$PORT"
umask 077
harness_scratch() {
    RUN=$(mktemp -d "$ROOT/tmp/$(basename -- "$0").XXXXXXXX") || exit 1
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
