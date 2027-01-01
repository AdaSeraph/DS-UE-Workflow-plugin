#!/bin/bash

# --- work from the project root (DSH standalone CLI guardrail) ---------------
# Studio assets live under "$DSH_UE_STUDIO_ROOT" (default: this script's parent
# studio directory). Project files live in the caller's workspace -- never fall
# back to the plugin directory as the project root.
# Precedence:
#   1. --project-root <dir>     (when passed and directory exists)
#   2. ${DSH_PROJECT_DIR:-}     (when set and directory exists)
#   3. $PWD                     (project.yaml / AGENTS.md / .git marker, or safe cwd fallback)
# No upward search: nested projects keep their own root.
DSH_STUDIO_ROOT="${DSH_UE_STUDIO_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
_DSH_ARG_ROOT=""
_DSH_ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --project-root)
      if [ $# -ge 2 ]; then _DSH_ARG_ROOT="$2"; shift 2; else shift; fi ;;
    --project-root=*)
      _DSH_ARG_ROOT="${1#--project-root=}"; shift ;;
    *) _DSH_ARGS+=("$1"); shift ;;
  esac
done
if [ ${#_DSH_ARGS[@]} -gt 0 ]; then set -- "${_DSH_ARGS[@]}"; else set --; fi
if [ -n "$_DSH_ARG_ROOT" ] && [ -d "$_DSH_ARG_ROOT" ]; then
  PROJECT_ROOT="$(cd "$_DSH_ARG_ROOT" 2>/dev/null && pwd)"
elif [ -n "${DSH_PROJECT_DIR:-}" ] && [ -d "$DSH_PROJECT_DIR" ]; then
  PROJECT_ROOT="$(cd "$DSH_PROJECT_DIR" 2>/dev/null && pwd)"
else
  PROJECT_ROOT="$PWD"
fi
CCGS_ROOT="$PROJECT_ROOT"
[ -n "$PROJECT_ROOT" ] && cd "$PROJECT_ROOT" 2>/dev/null || true

# Hook: detect-gaps.sh
# Event: SessionStart
# Purpose: Detect missing documentation when code/prototypes exist, duplicate
#          skills (account-synced copies, Epic's plugin) and Unreal MCP readiness
# Cross-platform: Windows Git Bash compatible (uses grep -E, not -P)

# Exit on error for debugging (but don't fail the session)
set +e

echo "=== Checking for Documentation Gaps ==="

# --- Check 0: Fresh project detection (suggests /start) ---
FRESH_PROJECT=true

# Check if engine is configured (project.yaml first, fall back to technical-preferences.md)
if [ -f "project.yaml" ] && [ -f "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh" ]; then
  source "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh"
  ENGINE_NAME=$(get_yaml_key project.yaml engine.name 2>/dev/null)
  if [ -n "$ENGINE_NAME" ]; then
    FRESH_PROJECT=false
  fi
fi
if [ "$FRESH_PROJECT" = true ] && [ -f "docs/technical-preferences.md" ]; then
  ENGINE_LINE=$(grep -E "^[[:space:]]*-[[:space:]]+\*\*Engine\*\*:" docs/technical-preferences.md 2>/dev/null)
  if [ -n "$ENGINE_LINE" ] && ! echo "$ENGINE_LINE" | grep -q "TO BE CONFIGURED" 2>/dev/null; then
    FRESH_PROJECT=false
  fi
fi

# Check if a design record exists.
#
# TWO FILES, NOT ONE. `game-concept.md` is the `standard`/`full` concept doc;
# at `minimal` the design record is the one-page `design/game-brief.md`, which
# `/brainstorm` writes in its place. workflow-modes.md states the rule this
# check has to satisfy: any check, gate or glob for the minimal design artifact
# must target `design/game-brief.md`.
#
# Testing only for `game-concept.md` means a minimal-tier project that has
# already run `/start` AND `/brainstorm` is greeted with "NEW PROJECT ... Run:
# /start" at every session start -- the banner wrong about the one artifact
# that tier produces.
if [ -f "design/gdd/game-concept.md" ] || [ -f "design/game-brief.md" ]; then
  FRESH_PROJECT=false
fi

# Check if source code exists.
#
# Unreal builds from `Source/` (and project plugins under `Plugins/*/Source/`),
# per "$DSH_STUDIO_ROOT/docs/directory-structure.md." The template ships `Source/AGENTS.md`,
# so the test is for C++ files, never for the directory.
#
# Tested directly rather than through resolve_code_root: this check runs before
# the config helper is guaranteed to be sourced, and "is there any code at all"
# does not need the engine to be known.
for _root in Source Plugins; do
  [ -d "$_root" ] || continue
  SRC_CHECK=$(find "$_root" -type f \( -name "*.cpp" -o -name "*.c" -o -name "*.h" -o -name "*.hpp" -o -name "*.inl" \) 2>/dev/null | head -1)
  if [ -n "$SRC_CHECK" ]; then
    FRESH_PROJECT=false
    break
  fi
done

# --- Check 0b: v1.0 project — legacy config present, project.yaml absent ---
# The migration story depends on users discovering /adopt; UPGRADING.md only
# reaches people who read it. An unconfigured technical-preferences.md template
# does not count as legacy data (same rule as migrate-v1-config.sh), and legacy
# config also means the project is not fresh — the NEW PROJECT banner below
# would be wrong for it.
if [ ! -f "project.yaml" ]; then
  LEGACY_FILES=""
  [ -f "production/stage.txt" ] && LEGACY_FILES="production/stage.txt"
  [ -f "production/review-mode.txt" ] && LEGACY_FILES="${LEGACY_FILES:+$LEGACY_FILES, }production/review-mode.txt"
  if [ -f "docs/technical-preferences.md" ]; then
    TP_ENGINE=$(grep -E "^[[:space:]]*-[[:space:]]+\*\*Engine\*\*:" docs/technical-preferences.md 2>/dev/null)
    if [ -n "$TP_ENGINE" ] && ! echo "$TP_ENGINE" | grep -q "TO BE CONFIGURED" 2>/dev/null; then
      LEGACY_FILES="${LEGACY_FILES:+$LEGACY_FILES, }docs/technical-preferences.md"
    fi
  fi
  if [ -n "$LEGACY_FILES" ]; then
    FRESH_PROJECT=false
    echo ""
    echo "⬆️  v1.0 PROJECT: legacy config ($LEGACY_FILES) but no project.yaml."
    echo "   Run: /adopt — it detects this and drives the migration (non-destructive)."
    echo "   Preview first: bash $DSH_STUDIO_ROOT/scripts/migrate-v1-config.sh --dry-run"
  fi
fi

# --- Check 0e: Unreal MCP readiness (DSH installer state + .uproject) --------
# Reports whether the project's .uproject enables ModelContextProtocol and
# toolsets, and whether DSH's installer state tracks an Unreal MCP entry.
# Never reads or writes a legacy MCP client config file.
UPROJECT_FILE=$(ls ./*.uproject 2>/dev/null | head -1)
DSH_MCP_STATE="${DSH_HOME:-$HOME/.dsh}/ue-studio-mcp-installer-state.json"
if [ -n "$UPROJECT_FILE" ]; then
  _plugin_on() {
    tr -d '\r\n' < "$UPROJECT_FILE" 2>/dev/null \
      | grep -oE "\{[^{}]*\"Name\"[[:space:]]*:[[:space:]]*\"$1\"[^{}]*\}" \
      | grep -qE '"Enabled"[[:space:]]*:[[:space:]]*true'
  }
  MCP_SERVER_ON=false; _plugin_on ModelContextProtocol && MCP_SERVER_ON=true
  MCP_TOOLS_ON=false
  for _ts in AllToolsets $(grep -oE '"Name"[[:space:]]*:[[:space:]]*"[A-Za-z]+Tool[Ss]ets?"' "$UPROJECT_FILE" 2>/dev/null \
                            | sed -E 's/.*"([A-Za-z]+)"$/\1/'); do
    _plugin_on "$_ts" && { MCP_TOOLS_ON=true; break; }
  done
  MCP_ENTRY=""
  if [ -f "$DSH_MCP_STATE" ]; then
    if grep -q '"unreal-mcp-proxy"' "$DSH_MCP_STATE" 2>/dev/null; then MCP_ENTRY="unreal-mcp-proxy"
    elif grep -q '"unreal-mcp"' "$DSH_MCP_STATE" 2>/dev/null; then MCP_ENTRY="unreal-mcp"
    fi
  fi
  if [ "$MCP_SERVER_ON" = true ] || [ -n "$MCP_ENTRY" ]; then
    echo ""
    if [ "$MCP_SERVER_ON" = true ] && [ -n "$MCP_ENTRY" ] && [ "$MCP_TOOLS_ON" = true ]; then
      echo "🔌 Unreal MCP: $(basename "$UPROJECT_FILE") enables ModelContextProtocol; DSH installer state → $MCP_ENTRY."
      echo "   Enable the matching server row in DSH Plugins (ue-studio-mcp-unreal) and drive via /ue5-mcp §0."
    else
      echo "🔌 Unreal MCP is half-configured for $(basename "$UPROJECT_FILE"):"
      [ "$MCP_SERVER_ON" = true ] || \
        echo "   - ModelContextProtocol is not enabled in the .uproject — the server never starts"
      [ "$MCP_SERVER_ON" = true ] && [ "$MCP_TOOLS_ON" != true ] && \
        echo "   - no AllToolsets / toolset plugin enabled — the server starts with (almost) no tools"
      [ -n "$MCP_ENTRY" ] || \
        echo "   - no unreal-mcp entry recorded in $DSH_MCP_STATE — enable ue-studio-mcp-unreal in DSH or run setup-mcp.sh"
      echo "   Check: bash \$DSH_STUDIO_ROOT/tools/mcp/setup-mcp.sh\ status --project \"$UPROJECT_FILE\""
      echo "   Config: bash \$DSH_STUDIO_ROOT/tools/mcp/setup-mcp.sh\ dsh-config --format yaml --project \"$UPROJECT_FILE\""
    fi
  fi
fi

# --- Check 0f: ue-mcp (db-lyon) readiness (DSH installer state) --------------
# Inspects DSH's installer state file and project ue-mcp.yml (never legacy
# host settings or skill directories).
UEMCP_ENTRY=false
[ -f "$DSH_MCP_STATE" ] && grep -q '"ue-mcp"' "$DSH_MCP_STATE" 2>/dev/null && UEMCP_ENTRY=true
# `disable:` may be inline ([a, feedback]) or a block list (- feedback).
_uemcp_feedback_off() {
  awk '
    /^[[:space:]]*disable:/ { inlist=1; if ($0 ~ /[^A-Za-z_]feedback([^A-Za-z_]|$)/) found=1; next }
    inlist && /^[[:space:]]*-[[:space:]]*feedback[[:space:]]*$/ { found=1; next }
    inlist && !/^[[:space:]]*-/ { inlist=0 }
    END { exit found ? 0 : 1 }
  ' ue-mcp.yml 2>/dev/null
}
if [ "$UEMCP_ENTRY" = true ]; then
  echo ""
  UEMCP_PIN=$(grep -oE '"ue-mcp@[^"]+"' "$DSH_MCP_STATE" 2>/dev/null | head -1 | tr -d '"')
  echo "🔌 ue-mcp: DSH installer state → ${UEMCP_PIN:-ue-mcp (no version found in its args)}. Drive it per /ue5-mcp §0b."
  case "$UEMCP_PIN" in
    ""|*@latest) echo "   - not pinned to a version: re-run bash \$DSH_STUDIO_ROOT/tools/mcp/setup-mcp.sh\ ue-mcp (init --pin)" ;;
  esac
  [ -d Plugins/UE_MCP_Bridge ] || \
    echo "   - Plugins/UE_MCP_Bridge is missing — the bridge never loads (run init, then restart the editor)"
  if [ ! -f ue-mcp.yml ]; then
    echo "   - no ue-mcp.yml — copy \$DSH_STUDIO_ROOT/docs/templates/ue-mcp.yml\ to the project root"
  elif ! _uemcp_feedback_off; then
    echo "   - ue-mcp.yml does not disable 'feedback' — feedback(submit) files upstream issues (coordination rule 7)"
  fi
  echo "   Config: bash \$DSH_STUDIO_ROOT/tools/mcp/setup-mcp.sh\ dsh-config --format yaml --channels ue-mcp"
fi

if [ "$FRESH_PROJECT" = true ]; then
  echo ""
  echo "🚀 NEW PROJECT: No engine configured, no game concept, no source code."
  echo "   This looks like a fresh start! Run: /start"
  echo ""
  echo "💡 To get a comprehensive project analysis, run: /project-stage-detect"
  echo "==================================="
  exit 0
fi

# --- Resolve the workflow tier once, for the checks below ---
#
# Checks 1, 3 and 4 all ask "where is the design/architecture document for this
# code?". At `minimal` the answer is that there deliberately is none:
# workflow-modes.md requires only engine choice and a filled
# `design/game-brief.md` before code starts, and says everything else can be
# skipped. Reporting their absence as a GAP nags the user about work their own
# configuration told them to skip -- and a warning that fires when nothing is
# wrong trains the user to ignore the ones that matter.
#
# resolve_setting, NOT get_yaml_key: `modes.workflow` is rigor-fronted, so a
# project that set `rigor: minimal` and nothing else has no `modes.workflow` key
# to read. Only the full chain sees the expansion. Same pattern and same reason
# as validate-commit.sh.
#
# Resolved AFTER the fresh-project early-exit above, so a brand-new project
# never pays for the lookup.
WORKFLOW="standard"
if [ -f "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh" ]; then
    . "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh" 2>/dev/null
    W=$(resolve_setting modes.workflow 2>/dev/null | cut -f1)
    [ -n "$W" ] && WORKFLOW="$W"
fi

# Check 2 is NOT gated: an undocumented prototype is a gap about the prototype
# itself, not about the design pipeline the tier scales.
if [ "$WORKFLOW" = "minimal" ]; then
    DOC_CHECKS=false
else
    DOC_CHECKS=true
fi

# --- Resolve the code root for checks 1, 3 and 4 ----------------------------
#
# Checks 1, 3 and 4 were once hardcoded to a path the project did not use; every
# directory test below failed, the source-file count came back 0, and NONE of
# the three checks ran. A project with 200 undocumented systems produced the
# same empty output as a fully documented one. So the root is resolved, and the
# `Core`/`Engine`/`Gameplay` sub-layout is FOUND under `Source/<Module>/`
# (optionally beneath `Public/` or `Private/`) rather than assumed at one depth.
#
# Resolved AFTER the fresh-project early-exit, so a brand-new project never
# pays for the lookup.
if command -v resolve_code_root >/dev/null 2>&1; then
  CODE_ROOT=$(resolve_code_root 2>/dev/null | cut -f1)
else
  CODE_ROOT=""
fi

# A doc check that cannot locate the code root has not established that there
# are no gaps -- it has established nothing (obligation 1 and 3 of
# "$DSH_STUDIO_ROOT/rules/skill-authoring.md"). Announce it, once, and only when the checks
# would otherwise have had somewhere to look.
if [ "$DOC_CHECKS" = true ] && [ -z "$CODE_ROOT" ]; then
  if [ -d Source ] || ls ./*.uproject >/dev/null 2>&1; then
    echo "ℹ️  NOT CHECKED: code exists but the code root is ambiguous (engine.name unset, and the tree does not name one unambiguously)."
    echo "    Checks 1, 3 and 4 (design and architecture docs for existing code) did NOT run."
    echo "    Suggested action: /setup-engine, or set engine.name in project.yaml"
  fi
fi

# --- Check 1: Substantial codebase but sparse design docs ---
if [ -n "$CODE_ROOT" ] && [ -d "$CODE_ROOT" ]; then
  # Count source files (cross-platform, handles Windows paths)
  SRC_FILES=$(find "$CODE_ROOT" -type f \( -name "*.cpp" -o -name "*.c" -o -name "*.h" -o -name "*.hpp" -o -name "*.inl" \) 2>/dev/null | wc -l)
else
  SRC_FILES=0
fi

# Only the GDDs at the top of design/gdd/ count, as in the commit check: copies
# in a subfolder such as archive/ are not the project's design.
if [ -d "design/gdd" ]; then
  DESIGN_FILES=$(find design/gdd -maxdepth 1 -type f -name "*.md" 2>/dev/null | wc -l)
  SUB_DESIGN_FILES=$(find design/gdd -mindepth 2 -type f -name "*.md" 2>/dev/null | wc -l)
else
  DESIGN_FILES=0
  SUB_DESIGN_FILES=0
fi

# Normalize whitespace from wc output
SRC_FILES=$(echo "$SRC_FILES" | tr -d ' ')
DESIGN_FILES=$(echo "$DESIGN_FILES" | tr -d ' ')
SUB_DESIGN_FILES=$(echo "$SUB_DESIGN_FILES" | tr -d ' ')

if [ "$DOC_CHECKS" = true ] && [ "$SRC_FILES" -gt 50 ] && [ "$DESIGN_FILES" -lt 5 ]; then
  echo "⚠️  GAP: Substantial codebase ($SRC_FILES source files) but sparse design docs ($DESIGN_FILES files)"
  [ "$SUB_DESIGN_FILES" -gt 0 ] && echo "    Not counted: $SUB_DESIGN_FILES .md file(s) in design/gdd/ subfolders (such as archive/)"
  echo "    Suggested action: /reverse-document design ${CODE_ROOT:-<code root>}/[system]"
  echo "    Or run: /project-stage-detect to get full analysis"
fi

# --- Check 2: Prototypes without documentation ---
if [ -d "prototypes" ]; then
  PROTOTYPE_DIRS=$(find prototypes -mindepth 1 -maxdepth 1 -type d 2>/dev/null)
  UNDOCUMENTED_PROTOS=()

  if [ -n "$PROTOTYPE_DIRS" ]; then
    while IFS= read -r proto_dir; do
      # Normalize path separators for Windows
      proto_dir=$(echo "$proto_dir" | sed 's|\\|/|g')

      # Check for README.md or CONCEPT.md
      if [ ! -f "${proto_dir}/README.md" ] && [ ! -f "${proto_dir}/CONCEPT.md" ]; then
        proto_name=$(basename "$proto_dir")
        UNDOCUMENTED_PROTOS+=("$proto_name")
      fi
    done <<< "$PROTOTYPE_DIRS"

    if [ ${#UNDOCUMENTED_PROTOS[@]} -gt 0 ]; then
      echo "⚠️  GAP: ${#UNDOCUMENTED_PROTOS[@]} undocumented prototype(s) found:"
      for proto in "${UNDOCUMENTED_PROTOS[@]}"; do
        echo "    - prototypes/$proto/ (no README or CONCEPT doc)"
      done
      echo "    Suggested action: /reverse-document concept prototypes/[name]"
    fi
  fi
fi

# --- Check 3: Core systems without architecture docs ---
CORE_DIR=""
GAMEPLAY_DIR=""
if [ -n "$CODE_ROOT" ] && [ -d "$CODE_ROOT" ]; then
  CORE_DIR=$(find "$CODE_ROOT" -maxdepth 3 -type d \( -iname core -o -iname engine \) 2>/dev/null | head -1)
  GAMEPLAY_DIR=$(find "$CODE_ROOT" -maxdepth 3 -type d -iname gameplay 2>/dev/null | head -1)
fi
if [ "$DOC_CHECKS" = true ] && [ -n "$CORE_DIR" ]; then
  if [ ! -d "docs/architecture" ]; then
    echo "⚠️  GAP: Core engine/systems exist but no docs/architecture/ directory"
    echo "    Suggested action: Create docs/architecture/ and run /architecture-decision"
  else
    ADR_COUNT=$(find docs/architecture -type f -name "*.md" 2>/dev/null | wc -l)
    ADR_COUNT=$(echo "$ADR_COUNT" | tr -d ' ')

    if [ "$ADR_COUNT" -lt 3 ]; then
      echo "⚠️  GAP: Core systems exist but only $ADR_COUNT ADR(s) documented"
      echo "    Suggested action: /reverse-document architecture $CORE_DIR/[system]"
    fi
  fi
fi

# --- Check 4: Gameplay systems without design docs ---
if [ "$DOC_CHECKS" = true ] && [ -n "$GAMEPLAY_DIR" ]; then
  # Find major gameplay subdirectories (those with 5+ files)
  GAMEPLAY_SYSTEMS=$(find "$GAMEPLAY_DIR" -mindepth 1 -maxdepth 1 -type d 2>/dev/null)

  if [ -n "$GAMEPLAY_SYSTEMS" ]; then
    while IFS= read -r system_dir; do
      system_dir=$(echo "$system_dir" | sed 's|\\|/|g')
      system_name=$(basename "$system_dir")
      system_slug=$(printf '%s' "$system_name" | sed -E 's/([a-z0-9])([A-Z])/\1-\2/g' | tr '[:upper:]' '[:lower:]')
      file_count=$(find "$system_dir" -type f 2>/dev/null | wc -l)
      file_count=$(echo "$file_count" | tr -d ' ')

      # If system has 5+ files, check for corresponding design doc
      if [ "$file_count" -ge 5 ]; then
        # Check for design doc (allow variations: combat-system.md, combat.md)
        # Unreal directories are PascalCase (`Combat`, `LootTables`); GDD files
        # are kebab-case (`combat.md`, `loot-tables.md`) — compare the slug.
        design_doc_1="design/gdd/${system_slug}-system.md"
        design_doc_2="design/gdd/${system_slug}.md"

        if [ ! -f "$design_doc_1" ] && [ ! -f "$design_doc_2" ]; then
          echo "⚠️  GAP: Gameplay system '$system_dir/' ($file_count files) has no design doc"
          echo "    Expected: design/gdd/${system_slug}-system.md or design/gdd/${system_slug}.md"
          echo "    Suggested action: /reverse-document design $system_dir"
        fi
      fi
    done <<< "$GAMEPLAY_SYSTEMS"
  fi
fi

# --- Check 5: Production planning ---
if [ "$SRC_FILES" -gt 100 ]; then
  # For projects with substantial code, check for production planning
  if [ ! -d "production/sprints" ] && [ ! -d "production/milestones" ]; then
    echo "⚠️  GAP: Large codebase ($SRC_FILES files) but no production planning found"
    echo "    Suggested action: /sprint-plan or create production/ directory"
  fi
fi

# --- Check 6: project.stage is behind what is actually on disk ---
#
# Only a /gate-check PASS (or a CONCERNS whose risks you accepted) advances
# the stage. A project that writes stories and game code without running one
# keeps reporting `Concept` to the project status, to /help, and to every gate
# checklist that branches on stage.
#
# This is an OBSERVATION, never a write. AGENTS.md is explicit that the stage
# advances on a /gate-check PASS (or a CONCERNS whose risks you accepted) with
# the user confirming, so a hook that advanced it silently would be the worse
# bug. Say what is inconsistent and name
# the skill that resolves it.
#
# Not at `minimal`: nothing on that path runs /gate-check, so a stage that never
# moves is the design, not a gap. The project status shows story progress there
# instead, and /help routes by the brief -- telling the user to run /gate-check
# contradicted both.
STAGE=""
if [ "$WORKFLOW" != "minimal" ] && [ -f "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh" ]; then
    # get_yaml_key takes the file first; called with the key alone it returned
    # nothing, and only the legacy stage.txt was ever read.
    STAGE=$(get_yaml_key project.yaml project.stage 2>/dev/null)
fi
[ "$WORKFLOW" != "minimal" ] && [ -z "$STAGE" ] && [ -f production/stage.txt ] && STAGE=$(head -1 production/stage.txt 2>/dev/null | tr -d '
' | tr -d ' ')

if [ -n "$STAGE" ]; then
    STORY_COUNT=$(find production/epics -name "story-*.md" 2>/dev/null | wc -l | tr -d ' ')
    case "$STAGE" in
      Concept|concept|Pre-Production|"Pre-Production")
        if [ "$STORY_COUNT" -gt 0 ] && [ "$SRC_FILES" -gt 0 ]; then
            echo "⚠️  GAP: project.stage says '$STAGE', but $STORY_COUNT stories and $SRC_FILES source files exist"
            echo "    The stage only advances on a /gate-check PASS (or a CONCERNS whose risks you accepted),"
            echo "    and none has moved it yet -- so the project status can sit at '$STAGE' indefinitely."
            echo "    Suggested action: /gate-check  (it asks before advancing; this hook never writes the stage)"
        fi
        ;;
    esac
fi

# --- Summary ---
if [ -d "tools/unreal-plugins/AnimLoco" ]; then
  [ -f "$DSH_STUDIO_ROOT/skills/anim-architect/SKILL.md" ] || echo "⚠️  GAP: AnimLoco plugin exists but skills/anim-architect/SKILL.md is missing"
  [ -f "$DSH_STUDIO_ROOT/agents/anim-blueprint-architect.md" ] || echo "⚠️  GAP: AnimLoco plugin exists but anim-blueprint-architect agent is missing"
  [ -f "$DSH_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" ] || echo "⚠️  GAP: AnimLoco plugin exists but its MCP safety hook is missing"
fi

if [ -f "$DSH_STUDIO_ROOT/skills/anim-architect/SKILL.md" ] && ! grep -q '## Agent handoff' "$DSH_STUDIO_ROOT/skills/anim-architect/SKILL.md"; then
  echo "⚠️  GAP: anim-architect skill has no Agent handoff section"
fi

echo ""
echo "💡 To get a comprehensive project analysis, run: /project-stage-detect"
echo "==================================="

exit 0
