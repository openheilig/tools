#!/bin/sh
# Flake gate for the deterministic opening (engine#15): N fresh imported-hero
# launches must each enter quest 11 unaided. Any miss fails the gate.
# Usage: sh drive/flake_gate.sh [N] [turns]
set -u
cd "$(dirname "$0")/.."
N="${1:-3}"
TURNS="${2:-180}"
PASS=0
for i in $(seq 1 "$N"); do
	pkill -f "harness.py" 2>/dev/null
	pkill -f "sash.server" 2>/dev/null
	sleep 2
	LUMINE_FRESH_CLASS=type_npc_zwerg LUMINE_FRESH_CAMPAIGN=underworld \
	LUMINE_FRESH_HERO=/home/rlinev/Projects/openheilig/donotpublish/install/save/hero06.pax \
	sh drive/lumine.sh --target openheilig --turns "$TURNS" --objective \
	"You are an imported Dwarf hero of Ancaria. Progress your current quest: when a path-ahead waypoint pixel is given, click clear ground there; when hostiles are near, click the nearest one to attack; when an NPC or a dialogue choice is in view, click it or the choice." \
	> "/tmp/flake_$i.log" 2>&1
	d=$(ls -dt /home/rlinev/Projects/openheilig/donotpublish/evidence/runs/harness/lumine-* | head -1)
	f=$(ls -v "$d"/game/*.json | tail -1)
	entered=$(jq -c '.entered' "$f" 2>/dev/null)
	# The certified opening (underworld_glorb_check) postcondition is the
	# quest chain entered: 11 mounted, 12 running after Lareniar.
	if echo "$entered" | grep -qE '11|12'; then
		echo "run $i: PASS entered=$entered ($d)"
		PASS=$((PASS + 1))
	else
		echo "run $i: FAIL entered=$entered ($d)"
	fi
done
echo "flake gate: $PASS/$N entered quest 11"
[ "$PASS" -eq "$N" ]
