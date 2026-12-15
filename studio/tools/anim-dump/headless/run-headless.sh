#!/usr/bin/env bash
# Headless L0 export of a project's Chooser / PoseSearch / AnimBP assets.
# Usage: run-headless.sh --engine <UE root> --project <abs .uproject> [--out <dir>] [--roots "/Game;/Plugin"]
#        [--script export_anim_assets.py | dump_animbp_graphs.py]   (default: export_anim_assets.py)
# Prints one result line: DONE | PARTLY DONE | NOT DONE, and exits 0 only on DONE.
set -u
ENGINE="" PROJECT="" OUT="" ROOTS="" SCRIPT_NAME="export_anim_assets.py"
while [ $# -gt 0 ]; do
  case "$1" in
    --engine) ENGINE="$2"; shift 2 ;;
    --project) PROJECT="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --roots) ROOTS="$2"; shift 2 ;;
    --script) SCRIPT_NAME="$2"; shift 2 ;;
    -h|--help) sed -n 2,5p "$0"; exit 0 ;;
    *) echo "unknown argument: $1"; exit 2 ;;
  esac
done
[ -n "$ENGINE" ] && [ -n "$PROJECT" ] || { echo "NOT DONE — --engine and --project are required"; exit 2; }
EDITOR="$ENGINE/Engine/Binaries/Win64/UnrealEditor-Cmd.exe"
[ -x "$EDITOR" ] || [ -f "$EDITOR" ] || { echo "NOT DONE — no editor at $EDITOR (build the engine first)"; exit 1; }
[ -f "$PROJECT" ] || { echo "NOT DONE — no project at $PROJECT"; exit 1; }
grep -q '"PythonScriptPlugin"' "$PROJECT" || { echo "NOT DONE — PythonScriptPlugin is not enabled in $PROJECT"; exit 1; }

HERE="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="$HERE/$SCRIPT_NAME"
[ -f "$SCRIPT" ] || { echo "NOT DONE — no script $SCRIPT"; exit 2; }
PROJDIR="$(dirname "$PROJECT")"
[ -n "$OUT" ] || OUT="$PROJDIR/Saved/AnimDistill"
LOG="$PROJDIR/Saved/anim_dump_run.log"
mkdir -p "$OUT" "$(dirname "$LOG")"

# Windows paths for the editor when running from Git Bash.
winpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
export ANIM_DUMP_OUT="$(winpath "$OUT")"
[ -n "$ROOTS" ] && export ANIM_DUMP_ROOTS="$ROOTS"

"$EDITOR" "$(winpath "$PROJECT")" -run=pythonscript -script="$(winpath "$SCRIPT")" \
  -unattended -nop4 -nosplash -NullRHI -stdout -FullStdOutLogOutput >"$LOG" 2>&1
CODE=$?

RESULT_LINE="$(grep -o 'ANIM_DUMP RESULT.*' "$LOG" | tail -1)"
PLUGIN_ERRORS="$(grep -E 'LogPluginManager: Error' "$LOG" | head -5)"
if [ -z "$RESULT_LINE" ]; then
  echo "NOT DONE — the export script never reported (editor exit $CODE). Log: $LOG"
  [ -n "$PLUGIN_ERRORS" ] && printf '%s\n' "$PLUGIN_ERRORS"
  exit 1
fi
FAILED="$(printf '%s' "$RESULT_LINE" | sed -E 's/.*failed=([0-9]+).*/\1/')"
EXPORTED="$(printf '%s' "$RESULT_LINE" | sed -E 's/.*exported=([0-9]+).*/\1/')"
if [ "$EXPORTED" = "0" ]; then
  echo "NOT DONE — 0 assets exported ($RESULT_LINE). Check ANIM_DUMP_ROOTS / classes. Log: $LOG"; exit 1
elif [ "$FAILED" != "0" ]; then
  echo "PARTLY DONE — $RESULT_LINE (see $OUT/report.json for each failure)"; exit 1
fi
echo "DONE — $RESULT_LINE"
