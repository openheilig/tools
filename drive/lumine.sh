#!/bin/sh
set -eu
. "$(dirname -- "$0")/../harness.sh"
[ -n "$ROOT" ] || { echo 'Use the private integrated tools checkout.' >&2; exit 1; }
player=$(realpath -e -- "$ROOT/../../lumine-tester")
exec "$player/Lumine2/server/.venv/bin/python" -B "$player/harness.py" --install "$INSTALL" "$@"
