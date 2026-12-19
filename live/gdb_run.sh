#!/bin/sh
# gdb_run.sh [SACRED_AUTO [seconds-before-first-sample [count]]] | --self-test
set -eu
. "$(dirname -- "$0")/../harness.sh"
harness_scratch
export LC_ALL=C DEBUGINFOD_URLS='' SAMPLE_AFTER=${2:-50} SAMPLE_COUNT=${3:-4}
if [ "${1:-}" = --self-test ]; then
    # The real capture library reads a live GLX back buffer. No retail inputs.
    export SAMPLE_AFTER=2 SAMPLE_COUNT=2 SACRED_SHOT=0 SACRED_SHOT_DIR="$RUN"
    shim_dir=$(sh "$TOOLS/shim/build.sh")
    gcc -m32 -g -o "$RUN/graphics-probe" "$TOOLS/drive/tests/graphics_probe.c" -lGL -lX11 -ldl
    set -- xvfb-run -a -s '-screen 0 1024x768x24' gdb -nx -batch \
        -ex "set environment LD_PRELOAD=$shim_dir/autopilot.so" -x "$RUN/sample.gdb" --args "$RUN/graphics-probe"
else
    require_native_release
    . "$TOOLS/drive/capture_output.sh"
    OUT=$RUN
    private_home
    cd "$INSTALL"
    cp lgp-state/saveindex "$HOME/.lgp/sacred/.saveindex"
    export GTK_RC_FILES="$PWD/conf/gtkrc" SACRED_AUTO=${1:-}
    set -- gdb -nx -batch -ex "set environment LD_LIBRARY_PATH=$PWD/shim" \
        -ex 'set environment LD_PRELOAD=xshim.so:libGL.so.1:autopilot.so' \
        -ex 'handle SIGSEGV nostop noprint pass' -x "$RUN/sample.gdb" --args ./sacred --withgl /usr/lib32 --nosound
fi

# GDB options must precede --args. Run both targets with the same sampler.
cat >"$RUN/sample.gdb" <<EOF
set pagination off
set confirm off
set startup-with-shell off
handle SIGSTOP stop print nopass
starti
source $TOOLS/live/sample_stacks.py
kill
quit
EOF
if ! timeout -k 3 600 "$@" >"$RUN/stacks.log" 2>&1; then
    cat "$RUN/stacks.log" >&2
    exit 1
fi
cat "$RUN/stacks.log"
[ "$(grep -c '^===== SAMPLE ' "$RUN/stacks.log")" = "$SAMPLE_COUNT" ]
if [ -f "$RUN/graphics-probe" ]; then
    magick "$RUN/sacred-0.ppm" "$RUN/capture.png"
    pixels=$(magick identify -format '%wx%h %[pixel:p{512,100}] %[pixel:p{512,700}]' "$RUN/capture.png")
    [ "$pixels" = '1024x768 srgb(255,0,0) srgb(0,0,255)' ] || { echo "Bad capture: $pixels" >&2; exit 1; }
    echo "PASS: $pixels"
fi
