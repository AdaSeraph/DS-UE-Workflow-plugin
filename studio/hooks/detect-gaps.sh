#!/bin/bash

# --- work from the project root ----------------------------------------------
# Every path below is repo-relative, so a hook invoked with a working directory
# that is not the repo root would silently read and write the WRONG TREE --
# returning a near-empty result instead of the session-recovery block, and
# creating stray trees such as docs/production/session-logs/ on write.
#
# PRECEDENCE IS LOAD-BEARING. A cwd that IS a project root carries real
# information and must win: a caller sitting inside another project means that
# project, not this one. Resolving to the script's own location first would
# override them. So, in order:
#   1. cwd holds project.yaml   -> cwd   (a project root)
#   2. cwd holds $DSH_UE_STUDIO_ROOT/       -> cwd   (a project root not yet configured),
#      unless cwd is itself named $DSH_UE_STUDIO_ROOT: a stray $DSH_UE_STUDIO_ROOT/ would
#      make $DSH_UE_STUDIO_ROOT/ a root, and the hooks would write $DSH_UE_STUDIO_ROOT/production/
#   3. CLAUDE_PROJECT_DIR       -> that  (populated in the hook environment),
#      unless it names a $DSH_UE_STUDIO_ROOT folder, for the same reason as rule 2
#   4. this script's location   -> <root>/.claude/hooks/../.. by construction
# Rule 4 always works and needs no environment at all; rules 1-2 stop it from
# overriding a caller that legitimately means somewhere else.
#
# NOT an upward search: that resolves a nested project to its parent's config.
if [ -f "project.yaml" ] || { [ -d "$DSH_UE_STUDIO_ROOT" ] && [ "${PWD##*/}" != "$DSH_UE_STUDIO_ROOT" ]; }; then
  CCGS_ROOT="$PWD"
elif [ -n "${CLAUDE_PROJECT_DIR:-}" ] && [ -d "${CLAUDE_PROJECT_DIR}" ] && case "${CLAUDE_PROJECT_DIR%/}" in */.claude|*\\$DSH_UE_STUDIO_ROOT) false ;; *) true ;; esac; then
  CCGS_ROOT="$CLAUDE_PROJECT_DIR"
else
  CCGS_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." 2>/dev/null && pwd)"
fi
[ -n "$CCGS_ROOT" ] && cd "$CCGS_ROOT" 2>/dev/null || true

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
if [ -f "project.yaml" ] && [ -f "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" ]; then
  source $DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh
  ENGINE_NAME=$(get_yaml_key project.yaml engine.name 2>/dev/null)
  if [ -n "$ENGINE_NAME" ]; then
    FRESH_PROJECT=false
  fi
fi
if [ "$FRESH_PROJECT" = true ] && [ -f "$DSH_UE_STUDIO_ROOT/docs/technical-preferences.md" ]; then
  ENGINE_LINE=$(grep -E "^[[:space:]]*-[[:space:]]+\*\*Engine\*\*:" $DSH_UE_STUDIO_ROOT/docs/technical-preferences.md 2>/dev/null)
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
# per $DSH_UE_STUDIO_ROOT/docs/directory-structure.md. The template ships `Source/CLAUDE.md`,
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
  if [ -f "$DSH_UE_STUDIO_ROOT/docs/technical-preferences.md" ]; then
    TP_ENGINE=$(grep -E "^[[:space:]]*-[[:space:]]+\*\*Engine\*\*:" $DSH_UE_STUDIO_ROOT/docs/technical-preferences.md 2>/dev/null)
    if [ -n "$TP_ENGINE" ] && ! echo "$TP_ENGINE" | grep -q "TO BE CONFIGURED" 2>/dev/null; then
      LEGACY_FILES="${LEGACY_FILES:+$LEGACY_FILES, }$DSH_UE_STUDIO_ROOT/docs/technical-preferences.md"
    fi
  fi
  if [ -n "$LEGACY_FILES" ]; then
    FRESH_PROJECT=false
    echo ""
    echo "⬆️  v1.0 PROJECT: legacy config ($LEGACY_FILES) but no project.yaml."
    echo "   Run: /adopt — it detects this and drives the migration (non-destructive)."
    echo "   Preview first: bash $DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh --dry-run"
  fi
fi

# --- Check 0c: project skill shadowed by a claude.ai-synced copy ---
# A skill enabled on the user's claude.ai account is synced into
# ~/.claude/skills/synced/<account>/<name>/ and listed to Claude as
# `anthropic-skills:<name>` NEXT TO the project skill of the same name, so the
# model sees both and can trigger either -- the account copy carries none of
# this studio's routing. The fix is a `skillOverrides` key in settings, and it
# must be the QUALIFIED name: the bare `<name>` key hides the PROJECT copy and
# leaves the account one (verified on DeepSeek Harness 2.1.281; a wildcard key
# matches nothing). See $DSH_UE_STUDIO_ROOT/docs/ue-skill-map.md § Account-synced copies.
#
# Derived, not listed: every project skill is compared against what is
# actually synced on this machine, so a newly imported skill is covered without
# editing this hook. No synced directory means no synced skills to shadow --
# a true negative, not a check that could not run. Runs before the
# fresh-project exit because a new project is exactly where this bites.
SYNCED_ROOT="${HOME:-}/.claude/skills/synced"
if [ -n "${HOME:-}" ] && [ -d "$SYNCED_ROOT" ] && [ -d "$DSH_UE_STUDIO_ROOT/skills" ]; then
  SHADOWED=""
  for _skill_dir in $DSH_UE_STUDIO_ROOT/skills/*/; do
    _name=$(basename "$_skill_dir")
    ls "$SYNCED_ROOT"/*/"$_name"/SKILL.md >/dev/null 2>&1 || continue
    # "off" and "user-invocable-only" both remove the copy from Claude's list.
    if ! grep -qE "\"anthropic-skills:${_name}\"[[:space:]]*:[[:space:]]*\"(off|user-invocable-only)\"" \
         $DSH_UE_STUDIO_ROOT/settings.json $DSH_UE_STUDIO_ROOT/settings.local.json "$DSH_UE_STUDIO_ROOT/settings.json" 2>/dev/null; then
      SHADOWED="${SHADOWED:+$SHADOWED }$_name"
    fi
  done
  if [ -n "$SHADOWED" ]; then
    echo ""
    echo "⚠️  DUPLICATE SKILLS: also synced from claude.ai and not hidden — Claude sees two copies:"
    echo "   $SHADOWED"
    echo "   Add under skillOverrides in $DSH_UE_STUDIO_ROOT/settings.json, one per name:"
    echo "     \"anthropic-skills:<name>\": \"off\"   (qualified — the bare name hides the project copy)"
  fi
fi

# --- Check 0d: Epic's DeepSeek Harness plugin installed next to the studio copy ---
# The studio carries EpicGames/unreal-engine-skills-for-claude-code-plugin --
# its unreal-mcp, create-toolset and unreal-skill skills and its SessionStart
# note -- merged into /ue5-mcp, /ue-toolset-authoring, /ue-mcp-skill-sync and
# Check 0e below ($DSH_UE_STUDIO_ROOT/engine-reference/unreal/epic-ue-skills-plugin.md). With
# the plugin also enabled, Claude sees both sets and either can trigger; the
# plugin's carry none of the studio's reconciliations or routing.
#
# skillOverrides CANNOT hide a plugin skill. Verified on DeepSeek Harness 2.1.304 by
# reading the init skills list: "<plugin>:<skill>": "off" and the bare name both
# left the plugin's skills listed, while the same keys hid a project skill and
# an anthropic-skills: copy. What works is `enabledPlugins` "<plugin>@<source>":
# false at project scope -- verified the same way for an account-synced
# (`@synced`) and an inline (`@inline`) plugin. $DSH_UE_STUDIO_ROOT/settings.json ships that
# key for the official marketplace id.
#
# Derived from the manifests installed on this machine, not from a guessed
# layout: any $DSH_UE_STUDIO_ROOT-plugin/plugin.json under ~/.claude/plugins naming the
# plugin. marketplaces/ is pruned -- it holds catalog clones that list plugins
# which are not installed. The source half of the id comes from the path
# (cache/<marketplace>/..., synced/...); a path that fits neither is reported
# with its location instead of being silently skipped.
EPIC_PLUGIN="unreal-engine-skills-for-claude-code"
PLUGINS_ROOT="${HOME:-}/.claude/plugins"
if [ -n "${HOME:-}" ] && [ -d "$PLUGINS_ROOT" ]; then
  EPIC_UNCOVERED=""
  while IFS= read -r _manifest; do
    grep -qE "\"name\"[[:space:]]*:[[:space:]]*\"${EPIC_PLUGIN}\"" "$_manifest" 2>/dev/null || continue
    _rel="${_manifest#"$PLUGINS_ROOT"/}"
    case "$_rel" in
      cache/*)  _src="${_rel#cache/}"; _src="${_src%%/*}" ;;
      synced/*) _src="synced" ;;
      *)        _src="" ;;
    esac
    if [ -z "$_src" ]; then
      _id="(source unknown: ${_manifest%/.claude-plugin/plugin.json})"
    else
      _id="${EPIC_PLUGIN}@${_src}"
      grep -qE "\"${_id}\"[[:space:]]*:[[:space:]]*false" \
        $DSH_UE_STUDIO_ROOT/settings.json $DSH_UE_STUDIO_ROOT/settings.local.json 2>/dev/null && continue
    fi
    case " $EPIC_UNCOVERED " in *" $_id "*) continue ;; esac
    EPIC_UNCOVERED="${EPIC_UNCOVERED:+$EPIC_UNCOVERED }$_id"
  done < <(find "$PLUGINS_ROOT" -maxdepth 7 -path "$PLUGINS_ROOT/marketplaces" -prune \
             -o -type f -path '*/.claude-plugin/plugin.json' -print 2>/dev/null)
  if [ -n "$EPIC_UNCOVERED" ]; then
    echo ""
    echo "⚠️  DUPLICATE MCP SKILLS: Epic's DeepSeek Harness plugin is installed and not disabled here:"
    echo "   $EPIC_UNCOVERED"
    echo "   Its unreal-mcp / create-toolset / unreal-skill are already merged into /ue5-mcp,"
    echo "   /ue-toolset-authoring and /ue-mcp-skill-sync. skillOverrides cannot hide plugin"
    echo "   skills — disable the plugin for this project in $DSH_UE_STUDIO_ROOT/settings.local.json:"
    echo "     \"enabledPlugins\": { \"<id above>\": false }"
  fi
fi

# --- Check 0e: Unreal MCP readiness (merged from Epic's unreal-context.sh) ---
# Epic's plugin injects a SessionStart note naming the .uproject and whether a
# .mcp.json exists. The studio already says it is Unreal-only, so this keeps the
# useful half: whether DeepSeek Harness can reach the editor through Epic's server,
# and the one-line fix when a step is missing. An OBSERVATION, never an action.
#
# Project root only, NOT an upward search (see the precedence note at the top).
# Silent when the project uses neither the server nor a .mcp.json: that is a
# project that does not drive the editor through MCP, a true negative.
# Text checks, not a JSON parser (no jq here): the file is flattened to one line
# and each plugin is read from the innermost {...} holding its "Name", so a
# neighbouring entry's "Enabled" can never answer for it. Plugin entries hold
# arrays, not nested objects, so the innermost braces are the entry.
UPROJECT_FILE=$(ls ./*.uproject 2>/dev/null | head -1)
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
  if [ -f .mcp.json ]; then
    if grep -q '"unreal-mcp-proxy"' .mcp.json 2>/dev/null; then MCP_ENTRY="unreal-mcp-proxy"
    elif grep -q '"unreal-mcp"' .mcp.json 2>/dev/null; then MCP_ENTRY="unreal-mcp"
    fi
  fi
  if [ "$MCP_SERVER_ON" = true ] || [ -n "$MCP_ENTRY" ]; then
    echo ""
    if [ "$MCP_SERVER_ON" = true ] && [ -n "$MCP_ENTRY" ] && [ "$MCP_TOOLS_ON" = true ]; then
      echo "🔌 Unreal MCP: $(basename "$UPROJECT_FILE") enables ModelContextProtocol; .mcp.json → $MCP_ENTRY."
      echo "   Drive the editor per /ue5-mcp §0 (list_toolsets → describe_toolset → call_tool)."
    else
      echo "🔌 Unreal MCP is half-configured for $(basename "$UPROJECT_FILE"):"
      [ "$MCP_SERVER_ON" = true ] || \
        echo "   - ModelContextProtocol is not enabled in the .uproject — the server never starts"
      [ "$MCP_SERVER_ON" = true ] && [ "$MCP_TOOLS_ON" != true ] && \
        echo "   - no AllToolsets / toolset plugin enabled — the server starts with (almost) no tools"
      [ -n "$MCP_ENTRY" ] || \
        echo "   - no unreal-mcp entry in .mcp.json — in the editor console run: ModelContextProtocol.GenerateClientConfig ClaudeCode"
      echo "   Fix: bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh epic   (steps: /ue5-mcp references/epic-server-setup.md)"
    fi
  fi
fi

# --- Check 0f: ue-mcp (db-lyon) readiness and the studio's install flags ---
# ue-mcp is the optional second MCP server (/ue5-mcp §0b). Its `init`, run
# without the studio flags, writes a feedback hook into $DSH_UE_STUDIO_ROOT/settings*.json
# and copies six skills into $DSH_UE_STUDIO_ROOT/skills/, both of which bypass the studio's
# routing; its feedback tool files issues upstream (coordination rule 7). This
# reports what it finds and never edits anything. Silent when no ue-mcp entry,
# skill copy or hook exists: a project that does not use ue-mcp.
UEMCP_ENTRY=false
[ -f .mcp.json ] && grep -q '"ue-mcp"' .mcp.json 2>/dev/null && UEMCP_ENTRY=true
UEMCP_STRAY=""
for _s in ue-mcp-workflow ue-mcp-blueprint ue-mcp-niagara ue-mcp-animation ue-mcp-native-cpp ue-mcp-epic-routing; do
  [ -d "$DSH_UE_STUDIO_ROOT/skills/$_s" ] && UEMCP_STRAY="$UEMCP_STRAY $_s"
done
UEMCP_HOOK=""
for _f in $DSH_UE_STUDIO_ROOT/settings.json $DSH_UE_STUDIO_ROOT/settings.local.json; do
  grep -q 'ue-mcp hook' "$_f" 2>/dev/null && UEMCP_HOOK="$UEMCP_HOOK $_f"
done
# `disable:` may be inline ([a, feedback]) or a block list (- feedback).
_uemcp_feedback_off() {
  awk '
    /^[[:space:]]*disable:/ { inlist=1; if ($0 ~ /[^A-Za-z_]feedback([^A-Za-z_]|$)/) found=1; next }
    inlist && /^[[:space:]]*-[[:space:]]*feedback[[:space:]]*$/ { found=1; next }
    inlist && !/^[[:space:]]*-/ { inlist=0 }
    END { exit found ? 0 : 1 }
  ' ue-mcp.yml 2>/dev/null
}
if [ "$UEMCP_ENTRY" = true ] || [ -n "$UEMCP_STRAY" ] || [ -n "$UEMCP_HOOK" ]; then
  echo ""
  if [ "$UEMCP_ENTRY" = true ]; then
    UEMCP_PIN=$(grep -oE '"ue-mcp@[^"]+"' .mcp.json 2>/dev/null | head -1 | tr -d '"')
    echo "🔌 ue-mcp: .mcp.json → ${UEMCP_PIN:-ue-mcp (no version found in its args)}. Drive it per /ue5-mcp §0b."
    case "$UEMCP_PIN" in
      ""|*@latest) echo "   - not pinned to a version: re-run bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh ue-mcp (init --pin) so the server and bridge move together" ;;
    esac
    [ -d Plugins/UE_MCP_Bridge ] || \
      echo "   - Plugins/UE_MCP_Bridge is missing — the bridge never loads (run init, then restart the editor)"
    if [ ! -f ue-mcp.yml ]; then
      echo "   - no ue-mcp.yml — copy $DSH_UE_STUDIO_ROOT/docs/templates/ue-mcp.yml to the project root"
    elif ! _uemcp_feedback_off; then
      echo "   - ue-mcp.yml does not disable 'feedback' — feedback(submit) files upstream issues (coordination rule 7)"
    fi
  else
    echo "🔌 ue-mcp leftovers without a ue-mcp entry in .mcp.json:"
  fi
  [ -n "$UEMCP_STRAY" ] && \
    echo "   - init copied ue-mcp's skills into $DSH_UE_STUDIO_ROOT/skills/:$UEMCP_STRAY — they are merged into /ue5-mcp, /ue-niagara-effects and /ue-animation-system; remove the copies (init --no-skills)"
  [ -n "$UEMCP_HOOK" ] && \
    echo "   - ue-mcp feedback hook in$UEMCP_HOOK — run: npx ue-mcp uninstall-hooks"
  echo "   Check: bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh status — set up again: bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh ue-mcp (flags: /ue5-mcp references/ue-mcp-server.md)"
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
if [ -f $DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh ]; then
    . $DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh 2>/dev/null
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
# $DSH_UE_STUDIO_ROOT/rules/skill-authoring.md). Announce it, once, and only when the checks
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
# keeps reporting `Concept` to the status line, to /help, and to every gate
# checklist that branches on stage.
#
# This is an OBSERVATION, never a write. $DSH_UE_STUDIO_ROOT/STUDIO.md is explicit that the stage
# advances on a /gate-check PASS (or a CONCERNS whose risks you accepted) with
# the user confirming, so a hook that advanced it silently would be the worse
# bug. Say what is inconsistent and name
# the skill that resolves it.
#
# Not at `minimal`: nothing on that path runs /gate-check, so a stage that never
# moves is the design, not a gap. The status line shows story progress there
# instead, and /help routes by the brief -- telling the user to run /gate-check
# contradicted both.
STAGE=""
if [ "$WORKFLOW" != "minimal" ] && [ -f $DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh ]; then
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
            echo "    and none has moved it yet -- so the status line can sit at '$STAGE' indefinitely."
            echo "    Suggested action: /gate-check  (it asks before advancing; this hook never writes the stage)"
        fi
        ;;
    esac
fi

# --- Summary ---
if [ -d "$DSH_UE_STUDIO_ROOT/tools/unreal-plugins/AnimLoco" ]; then
  [ -f "$DSH_UE_STUDIO_ROOT/skills/anim-architect/SKILL.md" ] || echo "⚠️  GAP: AnimLoco plugin exists but $DSH_UE_STUDIO_ROOT/skills/anim-architect/SKILL.md is missing"
  [ -f "$DSH_UE_STUDIO_ROOT/agents/anim-blueprint-architect.md" ] || echo "⚠️  GAP: AnimLoco plugin exists but anim-blueprint-architect agent is missing"
  [ -f "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" ] || echo "⚠️  GAP: AnimLoco plugin exists but its MCP safety hook is missing"
fi

if [ -f "$DSH_UE_STUDIO_ROOT/skills/anim-architect/SKILL.md" ] && ! grep -q '## Agent handoff' "$DSH_UE_STUDIO_ROOT/skills/anim-architect/SKILL.md"; then
  echo "⚠️  GAP: anim-architect skill has no Agent handoff section"
fi

echo ""
echo "💡 To get a comprehensive project analysis, run: /project-stage-detect"
echo "==================================="

exit 0
