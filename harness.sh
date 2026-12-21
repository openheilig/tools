# shellcheck shell=sh
# Sourced by drive/, parity/ and live/ scripts. Resolve symlinks before walking up.
TOOLS=$(CDPATH='' cd -P -- "$(dirname -- "$0")/.." && pwd) || exit 1
umask 077
ROOT=$(CDPATH='' cd -P -- "$TOOLS/../../.." && pwd) || exit 1
if [ "$TOOLS" = "$ROOT/work/m001-oracle/tools" ]; then
    PORT="$ROOT/work/m001-oracle/engine"
    if [ -n "${SACRED_PORT:-}" ] && [ "$(realpath -e -- "$SACRED_PORT")" != "$PORT" ]; then
        echo "Refusing non-integrated SACRED_PORT; use $PORT" >&2; exit 1
    fi
    "$ROOT/doctor" harness >&2 || exit 1
    INSTALL=$(realpath -e -- "${SACRED_INSTALL:-$ROOT/install}") || exit 1
    OPENHEILIG_EVIDENCE="$ROOT/evidence/runs"
else
    ROOT=
    PORT=$(realpath -e -- "${SACRED_PORT:-$TOOLS/../engine}") || exit 1
    INSTALL=$(realpath -e -- "${SACRED_INSTALL:?Set SACRED_INSTALL to an owned installation}") || exit 1
    : "${OPENHEILIG_EVIDENCE:?Set OPENHEILIG_EVIDENCE to a private absolute output directory}"
    case "$OPENHEILIG_EVIDENCE/" in
        "$PORT/"*|"$TOOLS/"*|"$INSTALL/"*) echo 'Output must be outside source and game directories.' >&2; exit 1 ;;
    esac
fi
[ -d "$PORT" ] && [ -d "$INSTALL" ] || exit 1
export SACRED_INSTALL="$INSTALL" SACRED_PORT="$PORT"
case "${0##*/}" in
    look.sh|session.sh|follow_parity.sh|grn_parity.sh|loggia_sweep.sh|replay_diff.sh|swap_walk.sh|verify_parity.sh)
        version=$(godot --version) || exit 2
        case "$version" in
            4.8.stable|4.8.stable.*) ;;
            *) echo "Godot 4.8 stable required; found $version" >&2; exit 2 ;;
        esac ;;
esac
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
    [ -n "$ROOT" ] || { echo 'Native capture requires a qualified private workspace.' >&2; exit 1; }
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
