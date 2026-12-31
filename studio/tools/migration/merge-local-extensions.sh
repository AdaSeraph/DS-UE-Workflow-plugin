#!/usr/bin/env bash
#
# merge-local-extensions.sh — import LOCAL additions (skills, legacy commands,
# agents, rules, hooks) from an older studio checkout into the DSH studio layout.
#
# WHY THIS EXISTS
#
# An older project fork may carry custom skills, legacy command markdown files,
# agents, rules, and reference files that this DSH bundle does not ship. This
# helper classifies every item, copies ONLY what the target tree does not
# already have, and writes a report listing every decision requiring human review.
#
# OBSERVATIONS, NEVER VERDICTS (STUDIO.md / AGENTS.md § Context Management).
# Never overwrites or deletes a file; always exits 0 after a completed run.
#
# USAGE (run from the studio root directory, e.g. "$DSH_UE_STUDIO_ROOT"):
#
#   bash tools/migration/merge-local-extensions.sh --from <old>            # dry run
#   bash tools/migration/merge-local-extensions.sh --from <old> --apply    # copy local-only items
#
#   <old> is either a project root (containing skills/ or a legacy studio folder)
#   or a direct backup directory containing skills/, agents/, or commands/.
#
#   --report <path>   report output path
#                     (default: production/migration/local-extensions-report.md)
#
# After --apply, integrate each copied skill using docs/ue-skill-map.md
# § "Adding a new Unreal knowledge skill".

set -u
export LC_ALL=C

FROM=""
APPLY=0
REPORT="production/migration/local-extensions-report.md"

while [ $# -gt 0 ]; do
  case "$1" in
    --from)
      [ $# -ge 2 ] || { echo "$1 requires a value" >&2; exit 2; }
      FROM="$2"; shift 2 ;;
    --apply)   APPLY=1; shift ;;
    --report)
      [ $# -ge 2 ] || { echo "$1 requires a value" >&2; exit 2; }
      REPORT="$2"; shift 2 ;;
    -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1 (see --help)" >&2; exit 2 ;;
  esac
done

if [ -z "$FROM" ]; then
  echo "usage: $0 --from <old project root or backup dir> [--apply] [--report <path>]" >&2
  exit 2
fi

# Normalise Windows paths (E:\Projects\x -> /e/Projects/x) for Git Bash.
case "$FROM" in
  [A-Za-z]:\\*|[A-Za-z]:/*)
    drive=$(printf '%s' "$FROM" | cut -c1 | tr 'A-Z' 'a-z')
    rest=$(printf '%s' "$FROM" | cut -c3- | tr '\\' '/')
    FROM="/$drive$rest" ;;
esac

LEGACY_DIR="$FROM/.claude"
if [ -d "$LEGACY_DIR" ]; then
  OLD_ROOT="$FROM"; OLD="$LEGACY_DIR"
elif [ -d "$FROM/skills" ] || [ -d "$FROM/agents" ] || [ -d "$FROM/commands" ]; then
  OLD_ROOT="$FROM"; OLD="$FROM"
else
  echo "no skills/, agents/, commands/, or legacy studio directory found under: $FROM" >&2
  exit 2
fi

if [ ! -f "docs/ue-skill-map.md" ]; then
  echo "run this from the root of the upgraded DSH studio tree (docs/ue-skill-map.md missing)" >&2
  exit 2
fi

NEW="."

RETIRED_SKILLS="create-epics-stories design-systems"
RETIRED_AGENTS="godot-specialist godot-gdscript-specialist godot-csharp-specialist godot-shader-specialist godot-gdextension-specialist unity-specialist unity-ui-specialist unity-shader-specialist unity-dots-specialist unity-addressables-specialist ue-rendering-specialist"

is_in() { case " $2 " in *" $1 "*) return 0 ;; esac; return 1; }

EXPECTED_SKILLS=$(grep -rhoE 'ue-[a-z0-9-]+[`*]{0,2} \*\(not in this studio' "$NEW/skills"/ue-*/SKILL.md 2>/dev/null \
  | sed -E 's/[`*]{0,2} \*\(not in this studio//' | sort -u | tr '\n' ' ')
EXPECTED_SKILLS="$EXPECTED_SKILLS $(grep -oE 'Also expected but absent: `[a-z0-9-]+`' "$NEW/docs/ue-skill-map.md" | sed -E 's/.*`([a-z0-9-]+)`/\1/' | tr '\n' ' ')"

mkdir -p "$(dirname "$REPORT")"
TMP="$REPORT.tmp"
: > "$TMP"
out() { printf '%s\n' "$*" >> "$TMP"; }

COPIED=0; PLANNED=0; SAME=0; DIFFERS=0; RETIRED=0; CONFLICT=0; GAPFILL=0

copy_new() {  # copy_new <src> <dst>  — never overwrites
  if [ -e "$2" ]; then return 1; fi
  if [ "$APPLY" = 1 ]; then
    mkdir -p "$(dirname "$2")" && cp -R "$1" "$2" && COPIED=$((COPIED+1))
  else
    PLANNED=$((PLANNED+1))
  fi
  return 0
}

MODE_WORD="would copy"; [ "$APPLY" = 1 ] && MODE_WORD="copied"

HEAD="# Local extensions merge report (DSH)

- From: \`$OLD\`
- Into: \`$(pwd)\`
- Mode: $([ "$APPLY" = 1 ] && echo '**apply** (local-only items copied; nothing overwritten)' || echo '**dry run** (nothing copied — re-run with `--apply`)')
- Date: $(date +%Y-%m-%d)

Observations only. Rows marked **decide** need manual review.
"

# ---------------------------------------------------------------- skills ----
out "## Skills (\`skills/\`)"
out ""
out "| Skill | Status | Action |"
out "|---|---|---|"
if [ -d "$OLD/skills" ]; then
  for d in "$OLD/skills"/*/; do
    d=${d%/}
    [ -f "$d/SKILL.md" ] || continue
    name=$(basename "$d")
    if [ -d "$NEW/skills/$name" ]; then
      if diff -rq "$d" "$NEW/skills/$name" >/dev/null 2>&1; then
        SAME=$((SAME+1)); out "| \`$name\` | identical to target | none |"
      else
        filled=""
        while IFS= read -r f; do
          rel=${f#"$d/"}
          if [ ! -e "$NEW/skills/$name/$rel" ]; then
            copy_new "$f" "$NEW/skills/$name/$rel" && { filled="$filled \`$rel\`"; GAPFILL=$((GAPFILL+1)); }
          fi
        done < <(find "$d" -type f)
        DIFFERS=$((DIFFERS+1))
        note="**decide** — target version kept; review local edits with \`diff -u skills/$name/SKILL.md $d/SKILL.md\`"
        [ -n "$filled" ] && note="$note; $MODE_WORD missing files:$filled"
        out "| \`$name\` | differs from target | $note |"
      fi
    elif is_in "$name" "$RETIRED_SKILLS"; then
      RETIRED=$((RETIRED+1)); out "| \`$name\` | retired upstream | not copied — superseded |"
    else
      tag="local-only"
      is_in "$name" "$EXPECTED_SKILLS" && tag="local-only — **expected** (referenced by an imported /ue-* skill)"
      if copy_new "$d" "$NEW/skills/$name"; then
        out "| \`$name\` | $tag | $MODE_WORD → \`skills/$name/\`; **integrate**: docs/ue-skill-map.md checklist |"
      fi
    fi
  done
else
  out "| — | no \`skills/\` directory in source tree | NOT CHECKED |"
fi
out ""

missing_expected=""
for s in $EXPECTED_SKILLS; do
  [ -d "$NEW/skills/$s" ] || [ -d "$OLD/skills/$s" ] || missing_expected="$missing_expected \`$s\`"
done
if [ -n "$missing_expected" ]; then
  out "> **Still missing after this merge:**$missing_expected"
  out ""
fi

# ------------------------------------------------------- legacy commands ----
out "## Legacy commands (\`commands/\`) → skills"
out ""
out "DSH loads skills from \`skills/<name>/SKILL.md\`. Nested \`commands/a/b.md\` becomes \`a-b\`."
out ""
out "| Command | Skill | Action |"
out "|---|---|---|"
if [ -d "$OLD/commands" ]; then
  while IFS= read -r f; do
    rel=${f#"$OLD/commands/"}
    name=$(printf '%s' "${rel%.md}" | tr '/' '-')
    if grep -qF "Converted from commands/$rel " "$NEW/skills/$name/SKILL.md" 2>/dev/null; then
      out "| \`/${rel%.md}\` | \`$name\` | already converted by an earlier run — none |"
      continue
    fi
    if [ -e "$NEW/skills/$name" ]; then
      CONFLICT=$((CONFLICT+1))
      out "| \`/${rel%.md}\` | \`$name\` | **decide** — skill with this name already exists; not converted |"
      continue
    fi
    fm=""; body="$(cat "$f")"
    if head -1 "$f" | grep -q '^---[[:space:]]*$'; then
      fm=$(awk 'NR==1{next} /^---[[:space:]]*$/{exit} {print}' "$f")
      body=$(awk 'BEGIN{n=0} /^---[[:space:]]*$/ && n<2 {n++; next} n>=2 {print}' "$f")
    fi
    get() { printf '%s\n' "$fm" | grep -m1 -E "^$1:" | sed -E "s/^$1:[[:space:]]*//"; }
    desc=$(get description); hint=$(get argument-hint); tools=$(get allowed-tools)
    [ -z "$desc" ] && desc="\"$(printf '%s\n' "$body" | grep -m1 -vE '^[[:space:]]*(#|$)' | cut -c1-200 | sed 's/"/'"'"'/g')\""
    [ -z "$hint" ] && hint='"[arguments]"'
    [ -z "$tools" ] && tools="Read, Glob, Grep"
    if [ "$APPLY" = 1 ]; then
      mkdir -p "$NEW/skills/$name"
      {
        echo "---"
        echo "name: $name"
        echo "description: $desc"
        echo "user-invocable: true"
        echo "metadata:"
        echo "  argument-hint: $hint"
        echo "  allowed-tools: $tools"
        echo "  dsh-adaptation: true"
        echo "---"
        echo ""
        echo "<!-- Converted from commands/$rel by tools/migration/merge-local-extensions.sh. -->"
        echo ""
        printf '%s\n' "$body"
      } > "$NEW/skills/$name/SKILL.md"
      COPIED=$((COPIED+1))
    else
      PLANNED=$((PLANNED+1))
    fi
    out "| \`/${rel%.md}\` | \`$name\` | $MODE_WORD as \`skills/$name/SKILL.md\`; **integrate** into docs/ue-skill-map.md |"
  done < <(find "$OLD/commands" -type f -name '*.md' | sort)
else
  out "| — | — | no \`commands/\` directory in source tree |"
fi
out ""

# ------------------------------------------------- agents, rules, hooks ----
section() {  # section <kind> <ext> <retired-list>
  kind="$1"; ext="$2"; retired="$3"
  out "## ${kind^} (\`$kind/\`)"
  out ""
  out "| Item | Status | Action |"
  out "|---|---|---|"
  if [ ! -d "$OLD/$kind" ]; then out "| — | no \`$kind/\` directory in source tree | NOT CHECKED |"; out ""; return; fi
  found=0
  for f in "$OLD/$kind"/*"$ext"; do
    [ -f "$f" ] || continue; found=1
    base=$(basename "$f"); name=${base%"$ext"}
    if [ -f "$NEW/$kind/$base" ]; then
      if cmp -s "$f" "$NEW/$kind/$base"; then SAME=$((SAME+1)); out "| \`$base\` | identical | none |"
      else DIFFERS=$((DIFFERS+1)); out "| \`$base\` | differs from target | **decide** — target kept; \`diff -u $kind/$base $f\` |"; fi
    elif [ -n "$retired" ] && is_in "$name" "$retired"; then
      RETIRED=$((RETIRED+1)); out "| \`$base\` | retired upstream (Unreal-only studio) | not copied |"
    elif [ "$kind" = hooks ]; then
      copy_new "$f" "$NEW/$kind/$base" && out "| \`$base\` | local-only | $MODE_WORD; **decide** — adapt as a standalone DSH CLI guardrail script |"
    else
      copy_new "$f" "$NEW/$kind/$base" && out "| \`$base\` | local-only | $MODE_WORD; **integrate** into the studio roster / docs |"
    fi
  done
  [ "$found" = 0 ] && out "| — | none found | — |"
  out ""
}
section agents .md "$RETIRED_AGENTS"
section rules .md ""
section hooks "" ""

# --------------------------------------------------- legacy host files ----
out "## Legacy host files (not copied automatically in DSH)"
out ""
if [ -f "$OLD/settings.json" ] || [ -f "$OLD/settings.local.json" ]; then
  out "- Legacy settings files detected in source checkout — **not copied**. DSH does not use per-repo lifecycle hook settings JSON; review any custom rules manually and apply standalone CLI guardrails under \`hooks/\` or DSH plugin configuration."
fi
if [ -d "$OLD/agent-memory" ]; then
  out "- Legacy per-agent memory directory detected in source checkout — **not copied**. Migrate relevant notes into workspace \`production/\` notes (see \`rules/agent-memory.md\`)."
fi
if [ -d "$OLD_ROOT/.agents" ]; then
  out "- \`.agents/\` found (project context such as \`ue-project-context.md\`) — keep it in your Unreal project root."
  if [ "$OLD_ROOT" != "$(pwd)" ] && [ ! -d ".agents" ]; then
    copy_new "$OLD_ROOT/.agents" ".agents" && out "  - $MODE_WORD → \`.agents/\`"
  fi
else
  out "- \`.agents/\`: none — skills fall back to \`project.yaml\` + engine reference."
fi
if [ -f "$OLD_ROOT/AGENTS.md" ] && [ "$OLD_ROOT" != "$(pwd)" ]; then
  out "- **decide** — source \`AGENTS.md\` found; merge project-specific rules into your workspace \`AGENTS.md\` / \`AGENTS.local.md\`."
fi
if [ -f "$OLD_ROOT/CLAUDE.md" ] && [ "$OLD_ROOT" != "$(pwd)" ]; then
  out "- **decide** — legacy project instruction file found in source checkout; port project-specific lines into your DSH workspace \`AGENTS.md\` / \`AGENTS.local.md\`."
fi
out ""

# --------------------------------------------------------------- summary ----
{
  printf '%s\n' "$HEAD"
  echo "## Summary"
  echo ""
  echo "| | Count |"
  echo "|---|---:|"
  echo "| Local-only items $([ "$APPLY" = 1 ] && echo copied || echo 'to copy') | $([ "$APPLY" = 1 ] && echo $COPIED || echo $PLANNED) |"
  echo "| Missing files filled into existing skills | $GAPFILL |"
  echo "| Identical to target | $SAME |"
  echo "| Differ from target (target kept — decide) | $DIFFERS |"
  echo "| Retired upstream (not copied) | $RETIRED |"
  echo "| Name conflicts (not converted — decide) | $CONFLICT |"
  echo ""
  echo "Next: for every row marked **integrate**, follow \`docs/ue-skill-map.md\` § *Adding a new Unreal knowledge skill*, then run \`/skill-test static all\`."
  echo ""
} > "$REPORT"
cat "$TMP" >> "$REPORT"
rm -f "$TMP"

echo "report: $REPORT"
echo "local-only $([ "$APPLY" = 1 ] && echo "copied: $COPIED" || echo "to copy: $PLANNED (dry run — add --apply)") · gaps filled: $GAPFILL · differ: $DIFFERS · retired: $RETIRED · conflicts: $CONFLICT"
exit 0
