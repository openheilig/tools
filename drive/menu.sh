#!/bin/sh
# menu.sh -- emit the autopilot script that walks RETAIL's main menu into a world.
#
#   sh analysis/tools/drive/menu.sh <route>            # prints the script
#   sh analysis/tools/drive/menu.sh <route> --ready     # prints the ms the world is up
#
#   new    Historical Ancaria -> Seraphim route, then Skip Tutorial.
#   m001-new / m001-load: observed ordinary-input bounded Seraphim route;
#          random loot and route acceptance must be checked, never assumed.
#   load   Load Game -> first save-list slot -> Load -> OK.  Fastest route, and
#          it lands in whatever ./SAVE/GAME01.PAK holds (Valor's Fortress here).
#
# Retail has NO command line or Settings.cfg way into a savegame -- the argv
# parser at 0x809302A accepts exactly -h/-v/-w/-f/-s/-n/-d/-g and REFUSES to
# start on anything else, and no key in the Settings.cfg table names a save or
# a map.  Clicking the menu is the only route in; that is what this file is.
#
# Feeding it to the harnesses:
#
#   sh analysis/tools/drive/shot.sh w "$(sh .../menu.sh load)" 20000,60000 90
#
#   DRIVE_RETAIL_PRELUDE="$(sh .../menu.sh load)" \
#   DRIVE_RETAIL_OFFSET=$(sh .../menu.sh load --ready) \
#   sh analysis/tools/drive/session.sh w "<script>" 0,2000
#
# ⚠️ Every timestamp here is wall-clock from process start, and the engine's
# menu is only ready ~5 s in.  A click that fires early is simply lost -- it is
# not queued -- which is what made three earlier runs look like dead input.
#
# ⚠️ The confirmation dialog after Load is NOT optional.  Omit the OK and the
# run sits on the dialog forever at ~242 log lines, reading exactly like a load
# hang.  Two investigations were lost to that.
#
# ponytail: named observation routes, not a general gameplay planner.
# Legacy new/load remain unchanged; add a route only for a declared witness.

set -u

ROUTE=${1:?usage: menu.sh new|load|m001-new|m001-load [--ready|--shots|--duration]}
WANT=${2:-}
SHOTS=
DURATION=

# In-game clicks need the cursor pinned first: the in-game UI tracks its own
# cursor by accumulating motion deltas, so a bare absolute click lands at an
# unknown offset.  `move 0 0` drives it into the top-left clamp; the next
# absolute move then has a known origin.  Menu clicks need none of this --
# the menu reads SDL_GetMouseState directly.
CLK() { printf '%s move 0 0; %s move %s %s; %s click %s %s' \
	"$1" "$(($1 + 1200))" "$2" "$3" "$(($1 + 2400))" "$2" "$3"; }

case $ROUTE in
new)
	# 512,287 Ancaria Campaign | 228,400 Seraphim | 605,715 Start Game
	# The Seraphim is the winged figure second from the left; clicking her
	# fills the name field ("Seraphim_", armour "Bronze") -- measured, not
	# assumed, /tmp/shot-seraphim/sacred-14000.png.
	S="6000 click 512 287; 12000 click 228 400; 16000 click 605 715"
	# She wakes in Silver Creek's cathedral with ONE dialog, "The Dream...",
	# up by t=25 s.  The Gladiator's extra "Welcome to Ancaria!" box is his
	# arena tutorial and never appears here.  608,635 is "Skip Tutorial",
	# which clears the tutorial for good; OK (370,635) only advances it.
	S="$S; $(CLK 28000 608 635)"
	READY=34000
	;;
load)
	# 512,414 Load Game | 455,353 first slot | 866,300 Load | 422,440 OK
	S="6000 click 512 414; 10000 click 455 353; 14000 click 866 300; 18000 click 422 440"
	READY=60000
	;;
m001-new)
	# Authored input from continuous-native-08, no fixed drop or RNG override.
	S="6000 click 512 287; 12000 click 228 400; 16000 click 605 715; 28000 move 1024 768; 29200 move 0 0; 30400 move 370 635; 31600 click 370 635; 36000 move 1024 768; 37200 move 0 0; 38400 move 622 487; 39600 click 622 487; 44000 move 1024 768; 45200 move 0 0; 46400 move 270 520; 47600 click 270 520; 62000 move 1024 768; 63200 move 0 0; 64400 move 512 512; 65600 click 512 512; 74000 move 1024 768; 75200 move 0 0; 76400 move 150 640; 77600 hold 150 640; 91000 release; 94000 move 1024 768; 95200 move 0 0; 96400 move 900 100; 97600 hold 900 100; 111000 release; 111100 key 32 65; 112000 move 1024 768; 113200 move 0 0; 114400 move 410 360; 115600 hold 410 360; 118000 key 32 65; 122000 key 32 65; 122200 release; 122300 key 97 38; 123000 key 105 31; 123300 move 1024 768; 123400 move 0 0; 123500 move 16 568; 123600 rclick 16 568; 123800 key 32 65; 124000 key 105 31; 124200 move 1024 768; 124300 move 0 0; 124400 move 450 735; 124500 click 450 735; 125500 move 1024 768; 126700 move 0 0; 127900 move 514 347; 129100 click 514 347; 130300 move 1024 768; 131500 move 0 0; 132700 move 455 353; 133900 click 455 353; 135100 move 1024 768; 136300 move 0 0; 137500 move 866 367; 138700 click 866 367; 139900 move 1024 768; 141100 move 0 0; 142300 move 422 440; 143500 click 422 440"
	READY=43000
	SHOTS="24250,56250,68250,92250,112250,117250,120250,121250,122900,123950,124950,134500,139350,144000"
	DURATION=146
	;;
m001-load)
	# Fresh process: load owned save, inspect, Continue, walk, inspect.
	S="6000 click 512 414; 10000 click 455 353; 14000 click 866 300; 18000 click 422 440; 19500 move 1024 768; 19600 move 0 0; 19700 move 450 735; 19800 click 450 735; 23500 move 1024 768; 23600 move 0 0; 23700 move 512 453; 23800 click 512 453; 24000 move 1024 768; 24100 move 0 0; 24200 move 150 640; 24300 hold 150 640; 29400 release; 29800 move 1024 768; 29900 move 0 0; 30000 move 450 735; 30100 click 450 735"
	READY=19100
	SHOTS="19100,20400,25250,30800"
	DURATION=33
	;;
*)
	printf 'menu.sh: unknown route "%s" (new|load|m001-new|m001-load)\n' "$ROUTE" >&2
	exit 2
	;;
esac

case $WANT in
--ready) printf '%s\n' "$READY" ;;
--shots|--duration)
	if [ -z "$DURATION" ]; then
		printf 'menu.sh: %s requires m001-new or m001-load\n' "$WANT" >&2
		exit 2
	fi
	if [ "$WANT" = --shots ]; then printf '%s\n' "$SHOTS"; else printf '%s\n' "$DURATION"; fi
	;;
'')      printf '%s\n' "$S" ;;
*)       printf 'menu.sh: unknown flag "%s"\n' "$WANT" >&2; exit 2 ;;
esac
