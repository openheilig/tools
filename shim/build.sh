#!/bin/sh
# Stage a new private build. Never replace libraries in an owned install.
set -eu
. "$(dirname -- "$0")/../harness.sh"
harness_scratch
OUT="$RUN"
CFLAGS="-m32 -shared -fPIC -O2"
cd "$(dirname "$0")"
gcc $CFLAGS -std=gnu99 -o "$OUT/autopilot.so"  autopilot.c
gcc $CFLAGS               -o "$OUT/xshim.so"    xshim.c
gcc $CFLAGS               -o "$OUT/filetrace.so" filetrace.c -ldl
gcc $CFLAGS               -o "$OUT/localetrace.so" localetrace.c -ldl
printf '%s\n' "$OUT"
