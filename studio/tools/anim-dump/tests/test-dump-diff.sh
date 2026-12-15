#!/usr/bin/env bash
# test-dump-diff.sh — checks tools/anim-dump/dump_diff.py against fixed fixtures.
# Usage: bash tools/anim-dump/tests/test-dump-diff.sh   (exit 0 = all checks pass)
set -uo pipefail
cd "$(dirname "$0")/../../.." || exit 2
D=tools/anim-dump/dump_diff.py
F=tools/anim-dump/tests/fixtures
PASS=0; FAILN=0
ok()  { PASS=$((PASS+1)); echo "PASS  $1"; }
bad() { FAILN=$((FAILN+1)); echo "FAIL  $1"; }

expect_rc() { # name want-rc cmd...
  local name=$1 want=$2; shift 2
  OUT=$("$@" 2>&1); local rc=$?
  [ "$rc" = "$want" ] && ok "$name (exit $rc)" || { bad "$name: exit $rc, wanted $want"; printf '%s\n' "$OUT"; }
}
expect_line() { # name fixed-string
  printf '%s\n' "$OUT" | grep -qF -- "$2" && ok "$1" || { bad "$1: missing line: $2"; printf '%s\n' "$OUT"; }
}

# anim: identical dumps
expect_rc "anim identical dumps report no difference" 0 python3 -I "$D" anim "$F/abp_expected.txt" "$F/abp_expected.txt"
expect_line "anim identical output says so" "no structural difference"

# anim: each planted change is reported, with its kind
expect_rc "anim changed dump reports differences" 1 python3 -I "$D" anim "$F/abp_expected.txt" "$F/abp_actual.txt"
expect_line "anim added state"       "+ [MovementSM] state Pivot"
expect_line "anim changed rule"      "~ [MovementSM] transition Move -> Stop: '!bHasMovementInput && Speed < 10.000000 [Std 0.15s] P1' -> '!bHasMovementInput [Std 0.15s] P1'"
expect_line "anim removed variable"  "- variable bHasMovementInput: bool"
expect_line "anim swapped sequence"  "+ node [MovementSM/Move] Sequence Player (Sequence=Run_Fwd) (x1)"
COUNT=$(printf '%s\n' "$OUT" | wc -l | tr -d ' ')
[ "$COUNT" = 5 ] && ok "anim reports exactly the 5 planted changes" || bad "anim reported $COUNT lines, wanted 5"

# anim: the AutoRule transition is parsed (dropping it must be reported)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
grep -v 'Stop -> Idle' "$F/abp_expected.txt" > "$TMP/no-auto.txt"
expect_rc "anim dropped AutoRule transition is a difference" 1 python3 -I "$D" anim "$F/abp_expected.txt" "$TMP/no-auto.txt"
expect_line "anim AutoRule transition parsed with its flags" "- [MovementSM] transition Stop -> Idle: (automatic) [Std 0.10s] P1 AutoRule"

# anim: header change
sed 's/Skeleton: SK_Mannequin/Skeleton: SK_Other/' "$F/abp_expected.txt" > "$TMP/skel.txt"
expect_rc "anim skeleton change is a difference" 1 python3 -I "$D" anim "$F/abp_expected.txt" "$TMP/skel.txt"
expect_line "anim skeleton reported" "~ header Skeleton: 'SK_Mannequin' -> 'SK_Other'"

# chooser: envelope vs bare data, identical content
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); json.dump({"status":"success","result":{"success":True,"data":d}},open(sys.argv[2],"w"))' \
  "$F/chooser_expected.json" "$TMP/wrapped.json"
expect_rc "chooser bridge envelope unwraps to the same table" 0 python3 -I "$D" chooser "$F/chooser_expected.json" "$TMP/wrapped.json"

# chooser: planted changes
expect_rc "chooser changed dump reports differences" 1 python3 -I "$D" chooser "$F/chooser_expected.json" "$F/chooser_actual.json"
expect_line "chooser changed cell"   '~ row 1 cells: ["True", {"Max": 600.0, "Min": 10.0}] -> ["True", {"Max": 600.0, "Min": 50.0}]'
expect_line "chooser changed result" '~ row 1 result: {"Asset": "/Game/Anim/PSD_Jog.PSD_Jog"} -> {"Asset": "/Game/Anim/PSD_Run.PSD_Run"}'
expect_line "chooser added nested"   "+ nested chooser /Game/Anim/CHT_Locomotion.CHT_Locomotion:NestedChooser_0"

# NOT ASSESSED: two non-dump text files must not "match" as two empty structures
printf 'hello\nworld\n' > "$TMP/not-a-dump.txt"
expect_rc "anim two non-dumps are NOT ASSESSED, not identical" 2 python3 -I "$D" anim "$TMP/not-a-dump.txt" "$TMP/not-a-dump.txt"
expect_line "anim non-dump named" "NOT ASSESSED: $TMP/not-a-dump.txt is not a BlueprintDumpTool dump"

# NOT ASSESSED: truncated rows with no difference in the compared part
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); d["rows_truncated"]=True; d["row_count"]=900; json.dump(d,open(sys.argv[2],"w"))' \
  "$F/chooser_expected.json" "$TMP/trunc.json"
expect_rc "chooser truncated identical dumps are NOT ASSESSED" 2 python3 -I "$D" chooser "$TMP/trunc.json" "$TMP/trunc.json"
expect_line "chooser truncation announced" "! PARTIAL — $TMP/trunc.json: rows truncated at 2 of 900"
# ...but a real difference still wins over the partial comparison
expect_rc "chooser truncated + changed still reports the difference" 1 python3 -I "$D" chooser "$TMP/trunc.json" "$F/chooser_actual.json"

# bad input
echo '{"nope": 1}' > "$TMP/bad.json"
expect_rc "chooser non-dump JSON is unreadable input" 2 python3 -I "$D" chooser "$F/chooser_expected.json" "$TMP/bad.json"
expect_rc "unknown mode is a usage error" 2 python3 -I "$D" material a b

echo "── $PASS passed, $FAILN failed"
[ "$FAILN" = 0 ]
