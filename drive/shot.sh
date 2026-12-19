#!/bin/sh
# Drive the game with an autopilot script and capture its framebuffer.
#
# This replaces blind clicking.  There is no external way to see the game
# (no XTEST, GNOME denies screenshots, SDL_VIDEODRIVER=x11 stalls the engine),
# so autopilot.so hooks SDL_GL_SwapBuffers and glReadPixels the back buffer
# itself.  Output is PPM (no libpng needed), converted to PNG for viewing.
#
#   sh analysis/tools/drive/shot.sh "<label>" "<SACRED_AUTO>" "<ms,ms,...>" [seconds]
#
# ponytail: one run per invocation -- the game grabs the display.

set -u
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
# A bare checkout resolves ROOT to the wrong place -- these scripts expect to
# sit at <workspace>/analysis/tools/<group>/. SACRED_INSTALL and SACRED_PORT
# are the way out when they do not.
INSTALL="${SACRED_INSTALL:-$ROOT/install}"
PORT="${SACRED_PORT:-$ROOT/godot-port}"
. "$(dirname "$0")/capture_output.sh"
LABEL=$1
SCRIPT=$2
SHOTS=$3
DUR=${4:-25}
new_capture "shot-$LABEL" "$SHOTS"
private_home

# ponytail: sound ON by default.  `--nosound` is STICKY -- the engine writes it
# back as `SOUND : 0` in ~/.lgp/sacred/settings.cfg and the config then beats
# the command line on every later run, so a harness that passes it silently
# mutes every future launch (this cost a whole misdiagnosis, see REPORT 2.15).
# Set SHOT_NOSOUND=1 only if you accept re-poisoning the config.
SND=${SHOT_NOSOUND:+--nosound}
SACRED_SHOT_DIR="$OUT" SACRED_PRELOAD=autopilot.so SACRED_AUTO="$SCRIPT" SACRED_SHOT="$SHOTS" \
    "$INSTALL/play.sh" $SND >"$OUT/stdout.txt" 2>&1 &
pid=$!
sleep "$DUR"
kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; wait "$pid" 2>/dev/null

for f in "$OUT"/sacred-*.ppm; do
    [ -e "$f" ] || continue
    b=$(basename "$f" .ppm)
    magick "$f" "$OUT/$b.png" && magick compare -metric AE "$f" "$OUT/$b.png" null: 2>/dev/null && rm -- "$f" || exit 1
done
mv -nT -- "$LOG" "$OUT/debug.log" || exit 1
for ms in $(printf '%s' "$SHOTS" | tr ',' ' '); do
    [ -s "$OUT/sacred-$ms.png" ] || { echo "Missing frame $ms" >&2; exit 1; }
done

lines=$(awk 'END{print NR}' "$OUT/debug.log" 2>/dev/null); [ -n "$lines" ] || lines=0
# `grep -c ... || echo 0` yields "0\n0" on no-match -- see AGENTS.md
failed=$(/usr/bin/grep -c 'CalcResults () type=0 FAILED' "$OUT/debug.log" 2>/dev/null); [ -n "$failed" ] || failed=0
printf '%-20s lines=%-6s failed=%-6s -> %s\n' "$LABEL" "$lines" "$failed" "$OUT"
ls "$OUT"/*.png 2>/dev/null
