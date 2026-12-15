#!/usr/bin/env bash
#
# project-coherence.sh — compare what `project.yaml` DECLARES against what the
# project actually IS.
#
# WHY THIS EXISTS
#
# Three defects share one shape: `project.yaml` is treated as the source of truth
# and is never reconciled against the artifact it describes.
#
#   1  engine.version says 5.8; the .uproject EngineAssociation says 5.7;
#      the editor on PATH is 5.7.3
#   2  commands.build / commands.test name a <project>.uproject that does not exist
#   3  commands.test runs `Automation RunTests` with no test module to run
#
# Prose in `/setup-engine` already names each of these, and prose does not hold
# on its own. What was missing was a step that reads back what was written.
#
# A subtler cause is handled elsewhere: `/setup-engine` writes an `Installed at
# pin time` row into VERSION.md, and a VERSION.md with no such row leaves that
# step no slot, so it vanishes without a trace. The row ships in the Unreal
# reference file, and check 1 below reads it.
#
# OBSERVATIONS, NEVER VERDICTS
#
# Per $DSH_UE_STUDIO_ROOT/STUDIO.md: a script that scores or judges will eventually contradict a mode
# or override it cannot see. This one prints what it compared and what it found,
# and always exits 0. The reader decides. A check that cannot run says so by
# name — silence is never treated as agreement.

set -u
export LC_ALL=C

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [ -n "${CLAUDE_PROJECT_DIR:-}" ] && [ -f "$CLAUDE_PROJECT_DIR/project.yaml" ]; then
  ROOT="$CLAUDE_PROJECT_DIR"
fi
cd "$ROOT" || exit 0

DIFFERS=0
CHECKED=0
SKIPPED=0

say()      { printf '%s\n' "$*"; }
match()    { CHECKED=$((CHECKED+1)); say "[MATCH]       $*"; }
differs()  { CHECKED=$((CHECKED+1)); DIFFERS=$((DIFFERS+1)); say "[DIFFERS]     $*"; }
skipped()  { SKIPPED=$((SKIPPED+1)); say "[NOT CHECKED] $*"; }

# Read one `key: value` from a named top-level block of project.yaml.
# Deliberately simple: this file is machine-written and two levels deep.
yaml_block_value() {
  block="$1"; key="$2"
  awk -v b="$block" -v k="$key" '
    $0 ~ "^"b":" { inb=1; next }
    inb && /^[a-zA-Z_]/ { inb=0 }
    inb && $0 ~ "^[[:space:]]+"k":" {
      sub("^[[:space:]]*"k":[[:space:]]*", "")
      gsub(/^"|"$/, "")
      print; exit
    }
  ' project.yaml 2>/dev/null
}

summarise() {
  say ""
  say "checked $CHECKED · differs $DIFFERS · not checked $SKIPPED"
  say ""
  say "Observations only — no verdict. 'not checked' is not agreement:"
  say "each line above names why that comparison could not be made."
  exit 0
}

# major.minor of the first version in $1.
vmm() { printf '%s' "$1" | grep -oE '[0-9]+\.[0-9]+' | head -1; }

say "=== project coherence ==="

if [ ! -f project.yaml ]; then
  skipped "everything — no project.yaml at the repo root. Run /start."
  summarise
fi

ENGINE="$(yaml_block_value engine name)"
VERSION="$(yaml_block_value engine version)"
ENGINE_PATH="$(yaml_block_value engine path)"

if [ -z "$ENGINE" ]; then
  skipped "every engine check — project.yaml has no engine.name. Run /setup-engine."
  summarise
fi

ENGINE_LC="$(printf '%s' "$ENGINE" | tr 'A-Z' 'a-z')"
VERFILE="$DSH_UE_STUDIO_ROOT/engine-reference/$ENGINE_LC/VERSION.md"

# --- 1. VERSION.md carries a recorded installed-version probe -----------------
if [ ! -f "$VERFILE" ]; then
  skipped "pinned-reference checks — $VERFILE does not exist"
else
  PINNED="$(grep -E '^\| \*\*Engine Version\*\* \|' "$VERFILE" \
            | sed -E 's/^\| \*\*Engine Version\*\* \| *//; s/ *\|$//')"
  INSTALLED_ROW="$(grep -E '^\| \*\*Installed at pin time\*\* \|' "$VERFILE" \
            | sed -E 's/^\| \*\*Installed at pin time\*\* \| *//; s/ *\|$//')"

  if [ -z "$INSTALLED_ROW" ]; then
    differs "$VERFILE has no 'Installed at pin time' row. /setup-engine is required to write one; its absence means the probe result was never recorded, not that the versions agree."
  elif printf '%s' "$INSTALLED_ROW" | grep -qE 'NOT DETERMINED'; then
    skipped "pinned-vs-installed — $VERFILE records '$INSTALLED_ROW'. A probe that did not run has not established a match."
  else
    match "VERSION.md records the installed version at pin time: $INSTALLED_ROW"
  fi

  # --- 2. project.yaml version vs the pinned reference ------------------------
  # Compared on major.minor, as check 3 does: engine.version is usually the full
  # release (5.7.3) and the pin the series (Unreal Engine 5.7).
  WANT2="$(vmm "$VERSION")"; GOT2="$(vmm "$PINNED")"
  if [ -z "$PINNED" ]; then
    skipped "project.yaml version vs pinned reference — no Engine Version row in $VERFILE"
  elif printf '%s' "$PINNED" | grep -qF 'NOT PINNED'; then
    # The template is a multi-version studio and ships unpinned. That is the
    # expected state before /setup-engine — but only while project.yaml agrees.
    if [ -z "$VERSION" ]; then
      skipped "project.yaml version vs pinned reference — nothing pinned yet (template state). Run /setup-engine."
    else
      differs "engine.version is '$VERSION' but $VERFILE is NOT PINNED. /setup-engine records the pin there; until it runs, agents read the multi-version reference without knowing which spans apply."
    fi
  elif [ -z "$VERSION" ]; then
    skipped "project.yaml version vs pinned reference — project.yaml has no engine.version"
  elif printf '%s' "$PINNED" | grep -qF "$VERSION" || { [ -n "$WANT2" ] && [ "$WANT2" = "$GOT2" ]; }; then
    match "engine.version ($VERSION) agrees with $VERFILE ($PINNED)"
  else
    differs "engine.version is '$VERSION' but $VERFILE pins '$PINNED'. Agents consult the reference file, so they will answer for a version the project does not declare."
  fi
fi

# --- 3. Declared version vs the editor actually installed --------------------
# Never start the editor to learn its version: UnrealEditor-Cmd has no -version
# flag (UE 5.8), so it opened the editor and ran until killed, and /smoke-check's
# step 0 waited for ever. Read the engine's own Engine/Build/Build.version
# instead, under the first engine root found: engine.path (/setup-engine writes
# the UE root there), the editor path in commands.test, the launcher folder for
# the .uproject's EngineAssociation, then UnrealEditor-Cmd on PATH. A candidate
# that is not itself a root is cut back to the folder above its last /Engine. A
# source build's EngineAssociation is a GUID with no folder to derive, so it
# adds nothing.
PROBE=""
if [ "$ENGINE_LC" != "unreal" ]; then
  skipped "every engine-binary check — engine.name is '$ENGINE'; this studio is Unreal-only and this script probes nothing else"
else
  UASSOC="$(sed -n 's/.*"EngineAssociation"[[:space:]]*:[[:space:]]*"\([0-9][0-9.]*\)".*/\1/p' ./*.uproject 2>/dev/null | head -1)"
  ULAUNCH=""
  if [ -n "$UASSOC" ]; then
    case "$(uname -s)" in
      Darwin) ULAUNCH="/Users/Shared/Epic Games/UE_$UASSOC" ;;
      Linux)  ;;
      *)      ULAUNCH="C:/Program Files/Epic Games/UE_$UASSOC" ;;
    esac
  fi
  UROOT=""
  for UCAND in \
    "$ENGINE_PATH" \
    "$(yaml_block_value commands test | grep -oE '"[^"]*UnrealEditor[^"]*"' | head -1 | tr -d '"')" \
    "$ULAUNCH" \
    "$(command -v UnrealEditor-Cmd 2>/dev/null)"; do
    [ -n "$UCAND" ] || continue
    UCAND="$(printf '%s' "$UCAND" | tr '\\' '/')"
    for UTRY in "$UCAND" "$(printf '%s' "$UCAND" | sed -E 's#^(.*)/Engine(/.*)?$#\1#')"; do
      if [ -f "$UTRY/Engine/Build/Build.version" ]; then UROOT="$UTRY"; break 2; fi
    done
  done
  if [ -n "$UROOT" ]; then
    UBV="$(tr -d '\r\n' < "$UROOT/Engine/Build/Build.version")"
    UMAJ="$(printf '%s' "$UBV" | grep -oE '"MajorVersion"[[:space:]]*:[[:space:]]*[0-9]+' | grep -oE '[0-9]+$')"
    UMIN="$(printf '%s' "$UBV" | grep -oE '"MinorVersion"[[:space:]]*:[[:space:]]*[0-9]+' | grep -oE '[0-9]+$')"
    UPAT="$(printf '%s' "$UBV" | grep -oE '"PatchVersion"[[:space:]]*:[[:space:]]*[0-9]+' | grep -oE '[0-9]+$')"
    [ -n "$UMAJ" ] && [ -n "$UMIN" ] && PROBE="$UMAJ.$UMIN${UPAT:+.$UPAT} (Engine/Build/Build.version)"
  fi

  if [ -z "$PROBE" ]; then
    skipped "declared version vs installed engine — no readable Engine/Build/Build.version under engine.path, the editor in commands.test, the launcher folder for the .uproject's EngineAssociation, or UnrealEditor-Cmd on PATH. A probe that could not run has not established absence."
  elif [ -z "$VERSION" ]; then
    skipped "declared version vs installed engine — project.yaml has no engine.version"
  else
    # Compare on major.minor: a patch difference is normal and not worth a flag.
    WANT="$(vmm "$VERSION")"
    GOT="$(vmm "$PROBE")"
    if [ -n "$WANT" ] && [ "$WANT" = "$GOT" ]; then
      match "engine.version $VERSION matches the installed engine ($PROBE)"
    else
      differs "engine.version is '$VERSION' but the installed engine reports '$PROBE'. Build, test and smoke commands all target the declared version."
    fi
  fi
fi

# --- 4. Declared version vs the .uproject EngineAssociation -------------------
UPROJECT="$(ls ./*.uproject 2>/dev/null | head -1)"
if [ -z "$UPROJECT" ]; then
  skipped ".uproject checks — no *.uproject at the repo root (the editor creates it; /setup-engine §7.5)"
else
  ASSOC="$(grep -oE '"EngineAssociation"[[:space:]]*:[[:space:]]*"[^"]*"' "$UPROJECT" | sed -E 's/.*:[[:space:]]*"([^"]*)"/\1/')"
  if [ -z "$ASSOC" ]; then
    skipped "EngineAssociation — $UPROJECT has none"
  elif ! printf '%s' "$ASSOC" | grep -qE '^[0-9]+\.[0-9]+'; then
    skipped "EngineAssociation — '$ASSOC' is a source-build identifier, not a version this script can compare"
  elif [ -z "$VERSION" ]; then
    skipped "EngineAssociation vs engine.version — project.yaml has no engine.version"
  else
    WANT="$(printf '%s' "$VERSION" | grep -oE '[0-9]+\.[0-9]+' | head -1)"
    if [ "$WANT" = "$(printf '%s' "$ASSOC" | grep -oE '^[0-9]+\.[0-9]+')" ]; then
      match "engine.version ($VERSION) agrees with $UPROJECT EngineAssociation ($ASSOC)"
    else
      differs "engine.version is '$VERSION' but $UPROJECT is associated with '$ASSOC'. The editor opens the project with its association, not with project.yaml."
    fi
  fi
fi

# --- 5. Rendering / physics ----------------------------------------------------
skipped "engine.rendering / engine.physics — Unreal spreads these across Config/*.ini console variables and project settings; this script does not map them to one file rather than guess"

# --- 6. Declared commands reference files that exist -------------------------
BUILD_CMD="$(yaml_block_value commands build)"
TEST_CMD="$(yaml_block_value commands test)"

if [ -z "$BUILD_CMD" ] && [ -z "$TEST_CMD" ]; then
  skipped "command checks — project.yaml declares no commands.build or commands.test"
else
  for CMD in "$BUILD_CMD" "$TEST_CMD"; do
    [ -z "$CMD" ] && continue
    NAMED="$(printf '%s' "$CMD" | grep -oE '[A-Za-z0-9_./-]+\.uproject' | head -1)"
    if [ -z "$NAMED" ]; then
      continue
    elif printf '%s' "$NAMED" | grep -q '<'; then
      differs "a command still names the placeholder '$NAMED'. Replace <project> with the real .uproject name before CI or /smoke-check runs it."
    elif [ -f "$NAMED" ]; then
      match "command names $NAMED and it exists"
    else
      differs "a command names '$NAMED' but that file does not exist. The command fails the first time CI or /smoke-check runs it."
    fi
  done

  if printf '%s' "$TEST_CMD" | grep -q 'Automation RunTests'; then
    if ls Source/*Tests/*.Build.cs >/dev/null 2>&1 || ls Plugins/*/Source/*Tests/*.Build.cs >/dev/null 2>&1; then
      match "commands.test runs Automation tests and a test module exists"
    else
      differs "commands.test runs 'Automation RunTests' but no Source/*Tests/*.Build.cs test module exists. At qa.level: minimal nothing ever creates it, so the run finds zero tests — which reads as a pass. /test-setup creates it."
    fi
  fi
fi

summarise
