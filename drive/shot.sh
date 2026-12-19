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
. "$(dirname -- "$0")/../harness.sh" || exit 1
. "$(dirname "$0")/capture_output.sh"
LABEL=$1
SCRIPT=$2
SHOTS=$3
DUR=${4:-25}
observer=${OPENHEILIG_CAPTURE_SHIM:-"$INSTALL/shim/autopilot.so"}
case "$observer" in
    /*[[:space:]:]*) echo 'Invalid preload path' >&2; exit 1 ;;
    /*) ;;
    *) echo 'Capture requires an absolute preload path' >&2; exit 1 ;;
esac
if ! /usr/bin/grep -aq 'SACRED_SHOT_DIR' "$observer"; then
    echo 'Capture refused: use a reviewed OPENHEILIG_CAPTURE_SHIM with private SACRED_SHOT_DIR support.' >&2
    exit 1
fi
require_native_release
new_capture "shot-$LABEL" "$SHOTS"
private_home

# ponytail: sound ON by default.  `--nosound` is STICKY -- the engine writes it
# back as `SOUND : 0` in ~/.lgp/sacred/settings.cfg and the config then beats
# the command line on every later run, so a harness that passes it silently
# mutes every future launch (this cost a whole misdiagnosis, see REPORT 2.15).
# Set SHOT_NOSOUND=1 only if you accept re-poisoning the config.
SND=${SHOT_NOSOUND:+--nosound}
SACRED_SHOT_DIR="$OUT" SACRED_PRELOAD="$observer" SACRED_AUTO="$SCRIPT" SACRED_SHOT="$SHOTS" \
    "$INSTALL/play.sh" $SND >"$OUT/stdout.txt" 2>&1 &
pid=$!
sleep "$DUR"
stop_owned "$pid"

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
