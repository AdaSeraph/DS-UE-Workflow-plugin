#!/usr/bin/env bash
# gen-wiring.sh — keep the skill <-> agent <-> MCP wiring derived, never hand-kept.
# Usage: bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-wiring.sh" [--check]
#
# Source of truth a human edits: "$DSH_UE_STUDIO_ROOT/docs/workflow-skill-map.md"
#   * the Owner column of each command row (one agent per workflow command)
#   * the Match and Agents columns of each § MCP channels row
# Everything else is DERIVED here from the files and rewritten:
#   * command rows: Tier (the skill's metadata.portability or portability:), Agents
#     (every agent the skill's files name in backticks or role preset references,
#     plus the director gates it runs), MCP (channels whose Match tokens appear in
#     the skill's files)
#   * MCP rows: Skills (every skill whose files match the channel's tokens)
#   * every agent's "## Studio Commands" section (Owner / Routed rows + MCP channels line)
# --check writes nothing: it prints what would change and exits 1 if anything would.
# Exit 2 = the map is missing or unreadable (wiring NOT ASSESSED, never a pass).
#
# Pure bash + grep/sed/awk — no jq, no python.

set -uo pipefail
STUDIO_ROOT="${DSH_UE_STUDIO_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
MAP="$STUDIO_ROOT/docs/workflow-skill-map.md"
CHECK=0; [ "${1:-}" = "--check" ] && CHECK=1
[ -f "$MAP" ] || { echo "gen-wiring: $MAP missing — wiring NOT ASSESSED" >&2; exit 2; }

TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
is_agent() { [ -f "$STUDIO_ROOT/agents/$1.md" ]; }
bt() { local o="" x; for x in "$@"; do o="$o${o:+, }\`$x\`"; done; printf '%s' "${o:-—}"; }

# Agents a skill's files name (backticks or role preset references), plus agents its director gates name.
named_agents() {
  local d="$STUDIO_ROOT/skills/$1" g
  {
    find "$d" -name '*.md' -exec cat {} +
    for g in $(grep -rhoE 'director-gates/[a-z0-9-]+\.md' "$d" 2>/dev/null | LC_ALL=C sort -u); do
      [ -f "$STUDIO_ROOT/docs/$g" ] && cat "$STUDIO_ROOT/docs/$g"
    done
  } | grep -oE '`[a-z][a-z0-9-]*`|subagent_type:? *[a-z][a-z0-9-]*|role:? *[a-z][a-z0-9-]*' \
    | sed -E 's/`//g; s/^(subagent_type|role):? *//' | LC_ALL=C sort -u \
    | while read -r a; do is_agent "$a" && printf '%s\n' "$a"; done
}

# MCP rows: id <TAB> tokens (\037-separated: a token may hold a space) <TAB> agents (space-separated)
sed -n '/^## MCP channels/,$p' "$MAP" | grep -E '^\| `[a-z0-9-]+` \|' \
  | awk -F'|' '{ id=$2; gsub(/[ `]/,"",id); m=$3; ag=$6
      n=split(m, a, "`"); toks=""; for(i=2;i<=n;i+=2) toks=toks (toks?"\037":"") a[i]
      n=split(ag, b, "`"); ags=""; for(i=2;i<=n;i+=2) ags=ags (ags?" ":"") b[i]
      print id "\t" toks "\t" ags }' > "$TMP/mcp"
[ -s "$TMP/mcp" ] || { echo "gen-wiring: no rows under § MCP channels in $MAP — NOT ASSESSED" >&2; exit 2; }

# Skills matching each channel (derived from disk, knowledge skills included).
while IFS=$'\t' read -r id toks ags; do
  IFS=$'\037' read -ra TOKS <<< "$toks"
  : > "$TMP/mcp.$id.raw"
  for t in "${TOKS[@]}"; do
    grep -rlE -- "$t" "$STUDIO_ROOT/skills" --include='*.md' 2>/dev/null \
      | while IFS= read -r hit; do
          rel="${hit#"$STUDIO_ROOT"/skills/}"
          printf '%s\n' "${rel%%/*}"
        done >> "$TMP/mcp.$id.raw"
  done
  LC_ALL=C sort -u "$TMP/mcp.$id.raw" > "$TMP/mcp.$id"
done < "$TMP/mcp"

# ── 1. Rewrite the map ───────────────────────────────────────────────────────
NEWMAP="$TMP/map"; : > "$NEWMAP"; : > "$TMP/rows"
SEC=""
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in "## "*) SEC="$line" ;; esac
  if [ "$SEC" != "## MCP channels" ] && printf '%s' "$line" | grep -qE '^\| `/[a-z0-9-]+` \| [a-z?]+ \| `[a-z0-9-]+` \|'; then
    cmd=$(printf '%s' "$line" | awk -F'|' '{print $2}' | tr -d ' `/')
    own=$(printf '%s' "$line" | awk -F'|' '{print $4}' | tr -d ' `')
    if [ ! -f "$STUDIO_ROOT/skills/$cmd/SKILL.md" ]; then printf '%s\n' "$line" >> "$NEWMAP"; continue; fi
    tier=$(sed -n '/^---$/,/^---$/p' "$STUDIO_ROOT/skills/$cmd/SKILL.md" | grep -m1 -E '^(  )?portability:' | sed -E 's/^[[:space:]]*portability:[[:space:]]*//')
    mapfile -t ags < <(named_agents "$cmd")
    mc=(); while IFS=$'\t' read -r id _ _; do grep -qx -- "$cmd" "$TMP/mcp.$id" && mc+=("$id"); done < "$TMP/mcp"
    printf '| `/%s` | %s | `%s` | %s | %s |\n' "$cmd" "${tier:-?}" "$own" "$(bt "${ags[@]}")" "$(bt "${mc[@]}")" >> "$NEWMAP"
    printf '%s\t%s\t%s\n' "$cmd" "$own" "${ags[*]}" >> "$TMP/rows"
  elif [ "$SEC" = "## MCP channels" ] && printf '%s' "$line" | grep -qE '^\| `[a-z0-9-]+` \|'; then
    id=$(printf '%s' "$line" | awk -F'|' '{print $2}' | tr -d ' `')
    mapfile -t sks < <(sed 's|^|/|' "$TMP/mcp.$id")
    printf '%s' "$line" | awk -F'|' -v s="$(bt "${sks[@]}")" 'BEGIN{OFS="|"} { $5=" " s " "; print }' >> "$NEWMAP"
  else
    printf '%s\n' "$line" >> "$NEWMAP"
  fi
done < "$MAP"

# ── 2. Rewrite each agent's Studio Commands section ──────────────────────────
for f in "$STUDIO_ROOT"/agents/*.md; do
  [ -f "$f" ] || continue
  a=$(basename "$f" .md)
  own=$(awk -F'\t' -v a="$a" '$2==a {print $1}' "$TMP/rows" | LC_ALL=C sort)
  rou=$(awk -F'\t' -v a="$a" '$2!=a { n=split($3,x," "); for(i=1;i<=n;i++) if(x[i]==a) print $1 }' "$TMP/rows" | LC_ALL=C sort)
  mch=(); while IFS=$'\t' read -r id _ ags; do case " $ags " in *" $a "*) mch+=("$id") ;; esac; done < "$TMP/mcp"
  {
    printf '## Studio Commands\n\n'
    printf 'Workflow commands that reach you. Authority: `<STUDIO>/docs/workflow-skill-map.md`\n'
    printf '(`bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" wiring` keeps this section in step\n'
    printf 'with it — edit the map, not this table). **Owner**: you are accountable for the command'\''s\n'
    printf 'result and its follow-up. **Routed**: the command spawns, gates or briefs you, or hands you\n'
    printf 'its output. When one of these runs with you inside it, load the matching skill.\n\n'
    printf '| Command | Role |\n|---|---|\n'
    for c in $own; do printf '| `/%s` | **Owner** |\n' "$c"; done
    for c in $rou; do printf '| `/%s` | Routed |\n' "$c"; done
    [ ${#mch[@]} -gt 0 ] && printf '\nMCP channels: %s — how each is turned on: its *Set up by* cell in `<STUDIO>/docs/workflow-skill-map.md` § MCP channels (`epic`, `ue-mcp`, `vibeue`, `blueprint-dump`, `anim-dump`, `animloco`: `bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" <channel>`, or `dsh-config` for DSH YAML/JSON); driving them: `/ue5-mcp`.\n' "$(bt "${mch[@]}")"
  } > "$TMP/sec"
  awk -v secf="$TMP/sec" '
    function emit(){ while ((getline l < secf) > 0) print l; close(secf); print ""; done=1 }
    /^## Studio Commands$/ { skip=1; next }
    skip && /^## / { skip=0 }
    skip { next }
    /^## Unreal Knowledge Skills$/ && !done { emit() }
    { print }
    END { if (!done) { print ""; while ((getline l < secf) > 0) print l } }
  ' "$f" | awk 'BEGIN{b=0} /^$/{b++; if(b>1) next; print; next} {b=0; print}' > "$TMP/agent.$a"
done

# ── 3. Apply or compare ──────────────────────────────────────────────────────
CHANGED=0
cmpput() {
  if ! cmp -s "$1" "$2"; then
    CHANGED=1
    if [ "$CHECK" = 1 ]; then printf '%s\n' "would change: $2"; diff -u "$2" "$1" | sed -n '3,40p' | sed 's/^/    /'
    else cat "$1" > "$2"; printf '%s\n' "updated: $2"; fi
  fi
}
cmpput "$NEWMAP" "$MAP"
for f in "$STUDIO_ROOT"/agents/*.md; do
  [ -f "$f" ] || continue
  cmpput "$TMP/agent.$(basename "$f" .md)" "$f"
done
[ "$CHANGED" = 0 ] && echo "gen-wiring: in sync"
[ "$CHECK" = 1 ] && [ "$CHANGED" = 1 ] && exit 1
exit 0
