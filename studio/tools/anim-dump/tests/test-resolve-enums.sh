#!/usr/bin/env bash
# test-resolve-enums.sh — fixture test for tools/anim-dump/mcp-live/resolve_enums.py
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../mcp-live/resolve_enums.py"
FIX="$HERE/fixtures/mcp-live"
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "NOT ASSESSED: no python 3.8+ on PATH"; exit 2; }
OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
"$PY" "$TOOL" "$FIX/dumps" "$FIX/dsl" "$OUT" >/dev/null || { echo "FAIL: resolver exited non-zero"; exit 1; }
R="$OUT/Fixture.txt"
pass=0 fail=0
check() { if grep -qF -- "$2" "$R"; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL: $1 — expected: $2"; fi; }
nocheck() { if grep -qF -- "$2" "$R"; then fail=$((fail + 1)); echo "FAIL: $1 — unexpected: $2"; else pass=$((pass + 1)); fi; }
check "function-name hint picks E_Gait"           'NewEnumerator1"«Run»'
check "switch case takes the switch's enum"       '(:NewEnumerator4«OnGround»'
check "second case of the same switch"            '(:NewEnumerator6«Sliding»)'
check "case line keeps its own text after strip"  '      (return 0.5))'
check "internal name unique to one enum"          'NewEnumerator5"«InAir»'
check "ambiguous without hint lists core enums"   'NewEnumerator0"«Gait.Walk|MovementState.Moving|Stance.Stand»'
nocheck "non-enum dumps are not read as enums"    'NewEnumerator9"«Bogus»'
check "unknown internal name left as is"          '(bind z "NewEnumerator9")'
echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
