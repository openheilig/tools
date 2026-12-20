# shellcheck shell=sh
# Sourced by the legacy drive scripts. No implicit reuse of a previous witness.
new_capture() {
    umask 077
    drive=$(cd -P -- "$(dirname -- "$0")" && pwd) || exit 1
    private=$(cd -P -- "$drive/../../../.." && pwd) || exit 1
    workflow=$private/evidence/runs/captures
    [ "$(realpath -m "$workflow")" = "$workflow" ] || exit 1
    mkdir -p "$workflow" || exit 1
    case $1 in ''|*[!A-Za-z0-9_-]*) echo 'Invalid capture label' >&2; exit 1;; esac
    printf '%s\n' "$2" | awk -F, 'NR != 1 || NF < 1 || NF > 64 {exit 1} {for(i=1;i<=NF;i++) if ($i !~ /^[0-9]+$/ || $i+0>2147483647 || (i>1 && $i+0<=$(i-1)+0)) exit 1}' || {
        echo 'Require 1–64 increasing millisecond timestamps' >&2; exit 1;
    }
    [ "$(df -Pk "$workflow" | awk 'END{print $4}')" -ge 5242880 ] || { echo 'Need 1 GiB capture space plus 4 GiB reserve' >&2; exit 1; }
    OUT="$workflow/$1"
    mkdir -m 700 -- "$OUT" || { echo "Refusing to reuse $OUT" >&2; exit 1; }
    export TMPDIR="$OUT" XDG_DATA_HOME="$OUT/data" XDG_CONFIG_HOME="$OUT/config" XDG_CACHE_HOME="$OUT/cache"
    printf 'Private output: %s\n' "$OUT" >&2
}

private_home() {
    profile=${SACRED_PROFILE_SOURCE:-"$HOME/.lgp/sacred"}
    HOME="$OUT/home"
    mkdir -p -- "$HOME/.lgp/sacred" || exit 1
    if [ -e "$profile" ] || [ -L "$profile" ]; then
        [ "$(realpath -e -- "$profile")" = "$profile" ] && [ -d "$profile" ] &&
            [ -z "$(find "$profile" -xdev ! -type d ! -type f -print -quit)" ] || exit 1
        for item in "$profile"/* "$profile"/.[!.]* "$profile"/..?*; do
            [ -e "$item" ] || continue
            [ "$item" != "$profile/debug.log" ] || continue
            cp -a -x --reflink=auto -- "$item" "$HOME/.lgp/sacred/" || exit 1
        done
    fi
    export HOME SACRED_ORACLE_HOME="$HOME"
    export LOG="$HOME/.lgp/sacred/debug.log"
}
