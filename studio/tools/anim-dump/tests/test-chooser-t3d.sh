#!/usr/bin/env bash
# test-chooser-t3d.sh — checks tools/anim-dump/headless/chooser_t3d_to_md.py against a synthetic fixture.
# Usage: bash tools/anim-dump/tests/test-chooser-t3d.sh   (exit 0 = all checks pass)
set -uo pipefail
cd "$(dirname "$0")/../../.." || exit 2
C=tools/anim-dump/headless/chooser_t3d_to_md.py
F=tools/anim-dump/tests/fixtures/headless
# python3 first (CI), then python (Windows, where python3 may be a Store stub that does not run).
PY=""; for c in python3 python; do "$c" -c "import sys; sys.exit(0 if sys.version_info >= (3, 7) else 1)" >/dev/null 2>&1 && { PY=$c; break; }; done
[ -n "$PY" ] || { echo "NOT ASSESSED — no Python 3.7+ found (tried python3, python)"; exit 2; }
PASS=0; FAILN=0
ok()  { PASS=$((PASS+1)); echo "PASS  $1"; }
bad() { FAILN=$((FAILN+1)); echo "FAIL  $1"; }
expect_line() { printf '%s\n' "$OUT" | grep -qF -- "$2" && ok "$1" || { bad "$1: missing line: $2"; printf '%s\n' "$OUT"; }; }

OUT=$("$PY" -I "$C" --enums "$F/enums" "$F/CHT_Fixture.t3d" 2>&1); RC=$?
[ "$RC" = 0 ] && ok "converter exits 0" || bad "converter exit $RC"

expect_line "root keeps its own columns after the nested definition (stack)" "### \`CHT_Fixture\` — 1 columns × 1 rows, fallback \`Moving\`"
expect_line "enum display name and MatchNotEqual"            "| 0 | ≠ Run | \`Moving\` |"
expect_line "nested table sized by highest index"           "### \`Moving\` — 3 columns × 3 rows"
expect_line "Bool reads RowValuesWithAny, not _DEPRECATED"  "| 0 | false | [20, +∞] | ? | \`PSD_Walk_Loops\` |"
expect_line "missing result element and disabled flag"     "| 1 (disabled) | Any | Any | ? | (empty result) |"
expect_line "struct member GUID suffix stripped"           "FloatRangeColumn: Inputs.Speed"
expect_line "column without rows is flagged, not blank"    "RandomizeColumn: Rand (rows not found)"
expect_line "closed range"                                 "| 2 | true | [0, 20] | ? | \`PSD_Walk_Starts\` |"

# without --enums the internal name is printed, never a guess
OUT=$("$PY" -I "$C" "$F/CHT_Fixture.t3d" 2>&1)
expect_line "no enum map -> internal name" "| 0 | ≠ NewEnumerator1 | \`Moving\` |"

echo "---"; echo "$PASS passed, $FAILN failed"
[ "$FAILN" = 0 ]
