#!/usr/bin/env bash
# studio-doctor — repo-wide health check for the agent layer.
# Usage: bash $DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh [section]
#   section: all (default) | structure | conventions | deadpaths | format | engine | hooks | index | routing | wiring | autoinvoke | lyra
#
# Exit: 0 = no FAIL, 1 = at least one FAIL.
#
# Design notes:
#  * Pure bash + grep. This machine has no `jq`; `python`/`python3` are Microsoft Store
#    stubs (see $DSH_UE_STUDIO_ROOT/skills/skill-hunt/SKILL.md Step 2). Do not add either as a dependency.
#  * Output uses printf '%s' for all file/path content — engine paths contain backslashes
#    and '%b' mangles them (`D:\UnrealEngine` -> "missing unicode digit for \U").
#  * Every check here earned its place by catching something real. A check that produces
#    noise gets tightened or deleted — a doctor that cries wolf gets ignored.
#  * Membership tests feed grep from a here-string (`grep -q PAT <<<"$VAR"`), never from a
#    pipe (`printf … | grep -q PAT`). Under pipefail, grep -q exits on its first match, the
#    writer can take SIGPIPE, and the pipeline reads as "no match" — intermittently. That
#    flipped present skills into NOLOAD between runs (2026-11-03).

set -uo pipefail
cd "$(git rev-parse --show-toplevel 2>/dev/null || echo .)" || exit 2

SECTION="${1:-all}"
FAILS=0; WARNS=0
P=$'\033[32mPASS\033[0m'; W=$'\033[33mWARN\033[0m'; F=$'\033[31mFAIL\033[0m'; C=$'\033[33mCAND\033[0m'
head_() { printf '\n\033[1m── %s ──\033[0m\n' "$1"; }
pass() { printf '  %s  %s\n' "$P" "$1"; }
warn() { printf '  %s  %s\n' "$W" "$1"; WARNS=$((WARNS+1)); }
fail() { printf '  %s  %s\n' "$F" "$1"; FAILS=$((FAILS+1)); }
info() { printf '        %s\n' "$1"; }
list() { while read -r l; do [ -n "$l" ] && printf '          %s\n' "$l"; done; }
want() { [ "$SECTION" = all ] || [ "$SECTION" = "$1" ]; }

SKILLS=$(find $DSH_UE_STUDIO_ROOT/skills -name SKILL.md 2>/dev/null | sort)
NSKILLS=$(printf '%s\n' "$SKILLS" | grep -c 'SKILL.md' || true)
SELF='studio-doctor'

# ── 0. Structure ─────────────────────────────────────────────────────────────
# A SKILL.md must sit at $DSH_UE_STUDIO_ROOT/skills/<name>/SKILL.md (depth 4). Anything deeper
# is a nested-extract accident: the Skill tool resolves by directory, so the skill
# is invisible while still looking present on disk.
if want structure; then
  head_ "Skill directory structure"
  NEST=$(printf '%s\n' "$SKILLS" | awk -F/ 'NF>4')
  if [ -z "$NEST" ]; then pass "every SKILL.md is at $DSH_UE_STUDIO_ROOT/skills/<name>/SKILL.md"
  else
    fail "SKILL.md nested too deep — these do not resolve as skills:"
    printf '%s\n' "$NEST" | list
    info "Fix: move the inner directory's contents up one level, then delete the empty shell."
  fi
  ORPH=$(find $DSH_UE_STUDIO_ROOT/skills -mindepth 1 -maxdepth 1 -type d 2>/dev/null \
         | while read -r d; do [ -f "$d/SKILL.md" ] || printf '%s\n' "$d"; done)
  if [ -z "$ORPH" ]; then pass "no skill directory is missing its SKILL.md"
  else warn "directory without SKILL.md:"; printf '%s\n' "$ORPH" | list; fi
fi

# ── 1. Foreign-convention regression ─────────────────────────────────────────
# Conventions from OTHER skill ecosystems silently no-op here. History: 32 skills
# once told agents to read `.agents/ue-project-context.md`, a file this project has
# never had. Dead references do not error — they waste a tool call, or read as
# "missing context" and stall the agent. This section is the regression guard.
if want conventions; then
  head_ "Foreign conventions (vendored-skill regressions)"

  # Four skills mention .agents/ on purpose: the one that authors it here, the one that
  # says "we don't have this", the two that document the incident itself, and
  # ue-gasp-asset-migration (its generator writes that file into a DIFFERENT, newly
  # created project -- it never tells an agent to read one in THIS project).
  ALLOW_AGENTS='ue-project-context|ue-cpp-foundations|skill-hunt|ue-gasp-asset-migration|'"$SELF"
  AG=$(grep -rl '\.agents/ue-project-context\.md' $DSH_UE_STUDIO_ROOT/skills --include=SKILL.md 2>/dev/null \
       | grep -vE "$ALLOW_AGENTS" || true)
  if [ -z "$AG" ]; then pass ".agents/ue-project-context.md — no unexpected referrers"
  else fail ".agents/ path referenced by skills that should not:"; printf '%s\n' "$AG" | list; fi

  # This project has no src/. UE source lives in <SOURCE_ROOT>/.
  SRC=$(grep -rlE '(^|[^a-zA-Z/`])src/' $DSH_UE_STUDIO_ROOT/skills --include=SKILL.md 2>/dev/null | grep -v "$SELF" || true)
  if [ -z "$SRC" ]; then pass "no src/ path assumptions (this project has Source/, not src/)"
  else warn "src/ mentioned — confirm each is not a path assumption:"; printf '%s\n' "$SRC" | list; fi

  # jq is not installed; bare python/python3 are Store stubs.
  JQ=$(grep -rlE '(^|[^a-z])jq ' $DSH_UE_STUDIO_ROOT/skills --include=SKILL.md 2>/dev/null | grep -vE "skill-hunt|$SELF" || true)
  [ -z "$JQ" ] && pass "no jq usage (jq is not installed here)" \
    || { fail "jq used but not installed — rewrite with node or 'py -X utf8':"; printf '%s\n' "$JQ" | list; }
  PY=$(grep -rlE '(^|[^a-zA-Z-])python3? ' $DSH_UE_STUDIO_ROOT/skills --include=SKILL.md 2>/dev/null | grep -vE "skill-hunt|$SELF" || true)
  [ -z "$PY" ] && pass "no bare python/python3 (Store stubs here; use 'py -X utf8')" \
    || { fail "bare python/python3 invoked — use 'py -X utf8':"; printf '%s\n' "$PY" | list; }

  # The studio is UE-only: other-engine API names in a skill are leftovers
  # carried in by a vendored source.
  GU=$(grep -rlE '\b(GDScript|MonoBehaviour|UnityEngine)\b' $DSH_UE_STUDIO_ROOT/skills --include=SKILL.md 2>/dev/null | grep -v "$SELF" || true)
  [ -z "$GU" ] && pass "no Godot/Unity engine-API leftovers (studio is UE-only)" \
    || { warn "Godot/Unity API mentioned — confirm deliberate:"; printf '%s\n' "$GU" | list; }
fi

# ── 2. Dead paths (baseline-differenced) ─────────────────────────────────────
# The library carries ~115 path references to project artifacts that legitimately do
# not exist yet (art bible, control manifest, sprint files) plus engine-relative and
# template paths. Those were triaged once (skill-hunt §5c, 2026-08-09) and frozen into
# deadpath-baseline.txt. Reporting them every run buries the signal, so this reports
# only what is NOT in the baseline — i.e. newly introduced references.
if want deadpaths; then
  head_ "Dead paths (new since baseline)"
  BASE="$DSH_UE_STUDIO_ROOT/skills/$SELF/deadpath-baseline.txt"
  NEW=0
  # The baseline was triaged against THIS repo. Drop `$DSH_UE_STUDIO_ROOT/` into a fresh project
  # and every design/production/docs reference looks "newly dead" at once — 73 of them
  # on first run, which buries any real finding. A whole tree being absent is one fact
  # about the project, not N defects in the library: report it once and stop counting.
  #
  # The discriminator is the CONTAINING DIRECTORY, not a hardcoded top-level list:
  #   dir missing  -> the project has not produced that category yet (baseline case (b))
  #   dir present, file missing -> a real dead reference (typo, rename, deletion)
  # A top-level-only list got this wrong: creating $DSH_UE_STUDIO_ROOT/engine-reference/ for the engine
  # pin made docs/ "exist" and re-flagged 9 docs/**/ artifacts a new project cannot have.
  ABSENT=""
  for t in design production docs; do [ -d "$t" ] || ABSENT="$ABSENT $t/"; done
  [ -n "$ABSENT" ] && info "studio doc tree not present ($(echo $ABSENT)) — references into it are not counted as dead"
  for f in $SKILLS; do
    d=$(dirname "$f"); rel="${f#$DSH_UE_STUDIO_ROOT/skills/}"
    while read -r p; do
      [ -z "$p" ] && continue
      [ -e "$p" ] && continue
      [ -e "$d/$p" ] && continue
      # Category this project has not produced yet → not a dead path (see note above).
      pdir=$(dirname "$p")
      [ "$pdir" != "." ] && [ ! -d "$pdir" ] && [ ! -d "$d/$pdir" ] && continue
      if [ -f "$BASE" ] && grep -qxF "$rel|$p" "$BASE"; then continue; fi
      printf '  %s  %s  ->  %s\n' "$C" "$rel" "$p"
      NEW=$((NEW+1))
    done < <(grep -oE '`[^`]+`' "$f" 2>/dev/null | tr -d '`' \
             | grep -E '\.(md|json|ini|cs|uproject|usf|ush)$' \
             | grep -v '[][<>*? ]' | grep '/' | sort -u)
  done
  if [ "$NEW" -eq 0 ]; then
    pass "no new unresolved path references"
    [ -f "$BASE" ] && info "baseline: $(grep -vc "^#" "$BASE") known-OK reference(s), triaged per skill-hunt §5c"
  else
    warn "$NEW new candidate(s) — classify each before accepting:"
    info "(a) foreign convention -> FIX  |  (b) project artifact not yet produced -> add to baseline"
    info "(c) engine/external/illustrative -> add to baseline. Rules: skill-hunt §5c"
    info "Accept:  printf '%s\\n' 'skill/SKILL.md|the/path.md' >> $BASE"
  fi
fi

# ── 3. Format compliance ─────────────────────────────────────────────────────
# skill-authoring-conventions.md §6 audits `ue-*` only — the knowledge skills. The
# workflow/slash-command skills predate the convention and are a separate backlog,
# so they are counted, not failed. Widening this to all 146 was the first false
# positive this script produced; the scope is deliberate.
if want format; then
  head_ "Skill format (skill-authoring-conventions.md §6)"
  UE=$(printf '%s\n' "$SKILLS" | grep -E '\$DSH_UE_STUDIO_ROOT/skills/ue' || true)
  NUE=$(printf '%s\n' "$UE" | grep -c . || true)
  info "$NSKILLS skills total; $NUE in scope (ue-*)"
  # Anchored heading patterns: an unanchored "## Activation" was satisfied by
  # "## Activation model" (GAS ability activation) in a skill with no when-to-use
  # section at all.
  for sec in "## Activation" "## Verification Checklist"; do
    case "$sec" in
      "## Activation") pat='^## Activation[[:space:]]*(/|$)' ;;
      *)               pat="^$sec" ;;
    esac
    MISS=$(grep -LE "$pat" $UE 2>/dev/null || true)
    N=$(printf '%s' "$MISS" | grep -c . || true)
    if [ "$N" -eq 0 ]; then pass "all ue-* skills have '$sec'"
    else fail "$N ue-* skill(s) missing '$sec':"; printf '%s\n' "$MISS" | sed 's|$DSH_UE_STUDIO_ROOT/skills/||;s|/SKILL.md||' | list; fi
  done
  OTHER=$(grep -LE '^## Activation[[:space:]]*(/|$)' $(printf '%s\n' "$SKILLS" | grep -vE '\$DSH_UE_STUDIO_ROOT/skills/ue') 2>/dev/null | grep -c . || true)
  [ "$OTHER" -gt 0 ] && info "$OTHER workflow skill(s) lack '## Activation' — out of §6 scope, tracked as backlog"

  # frontmatter name: must equal directory name — the Skill tool resolves by directory.
  MIS=""
  for f in $SKILLS; do
    dir=$(basename "$(dirname "$f")")
    nm=$(grep -m1 '^name:' "$f" 2>/dev/null | sed 's/^name:[[:space:]]*//;s/[[:space:]]*$//;s/^["'"'"']//;s/["'"'"']$//')
    [ "$nm" != "$dir" ] && MIS="$MIS$dir  (frontmatter: ${nm:-<none>})"$'\n'
  done
  [ -z "$MIS" ] && pass "every frontmatter 'name:' matches its directory" \
    || { fail "name/directory mismatch — the Skill tool resolves by directory:"; printf '%s' "$MIS" | list; }
fi

# ── 3b. Portability contract (skill-portability.md) ──────────────────────────
# The library serves more than one UE project. A skill that hardcodes THIS
# project's identity does not fail loudly elsewhere — it silently runs the wrong
# build target or globs an empty path. That is why these are FAILs, not warnings.
if want format; then
  head_ "Portability (skill-portability.md §3/§6)"

  NOTAG=$(grep -L '^portability:' $SKILLS 2>/dev/null || true)
  N=$(printf '%s' "$NOTAG" | grep -c . || true)
  [ "$N" -eq 0 ] && pass "every skill declares a portability tier" \
    || { fail "$N skill(s) missing 'portability:' frontmatter:"; printf '%s\n' "$NOTAG" | sed 's|$DSH_UE_STUDIO_ROOT/skills/||;s|/SKILL.md||' | list; }

  # Hardcoded project identity / machine paths, anywhere in any tier.
  # Provenance evidence is exempt by §3 — but the keyword often sits on the line
  # ABOVE the path (YAML continuation, "核实基准 / Verified against:" headers), so
  # match a 2-line window rather than the hit line alone. Line-only matching was
  # this check's first false-positive batch.
  # Identity tokens are DERIVED (skill-authoring rule 5): the names of THIS
  # project (*.uproject, Source/<Module>/) plus the origin project this studio
  # was distilled from (ProjectZero/Hakoniwa — history, kept because its names
  # are what earlier leaks carried). Short or generic names are skipped: a
  # 4-letter module name would fire on ordinary prose.
  IDS="ProjectZero|Hakoniwa"
  for u in *.uproject Source/*/; do
    [ -e "$u" ] || continue
    n=$(basename "${u%/}" .uproject); n=${n%Editor}; n=${n%Tests}
    [ ${#n} -ge 5 ] || continue
    case "|$IDS|" in *"|$n|"*) ;; *) IDS="$IDS|$n" ;; esac
  done
  info "identity tokens: $IDS"
  # Portable awk only: mawk (Debian/Ubuntu default) has no IGNORECASE and panics on
  # the `{1,2}` interval this regex once used — with stderr discarded, that made the
  # whole check pass silently. Lowercase explicitly; treat an awk failure as a FAIL.
  BAD=""; AWKERR=""
  for f in $SKILLS; do
    d=$(dirname "$f")
    case "$(basename "$d")" in "$SELF") continue ;; esac   # this script carries the patterns
    h=$(find "$d" -type f \( -name '*.md' -o -name '*.sh' \) -exec awk -v ids="$IDS" '
      BEGIN { ids = tolower(ids) }
      { l = tolower($0); win = tolower(p2 "\n" p1 "\n" $0)
        if ((l ~ ids || l ~ /[a-z]:[\\\/][\\\/]?(unrealengine|ue_project|users)/) &&
            win !~ /verified|provenance|核实|读盘确认|build\.version/) { print FILENAME ":" FNR }
        p2 = p1; p1 = $0 }
    ' {} + 2>&1) || AWKERR="$AWKERR$(basename "$d")"$'\n'
    [ -n "$h" ] && BAD="$BAD$(basename "$d")"$'\n'
  done
  [ -n "$AWKERR" ] && { fail "identity/path scan could not run (awk error) — NOT ASSESSED for:"; printf '%s' "$AWKERR" | list; }
  [ -z "$BAD" ] && pass "no hardcoded project identity or machine paths" \
    || { fail "hardcoded identity/path outside provenance records:"; printf '%s' "$BAD" | list; }

  # Tier discipline: universal must not DEPEND on the studio doc tree.
  # A pointer explicitly marked optional ("本模板" / "本仓库" / "this template" /
  # "if it has one"), or a provenance record, is not a dependency — the skill still
  # works where the tree is absent. Anything else is an unconditional reach.
  # Scope matches skill-portability.md §1 (tier table), which includes $DSH_UE_STUDIO_ROOT/docs/ and the
  # engine-reference library — not just design/production. An earlier version of
  # this check omitted both and passed a skill that hard-pointed at VERSION.md.
  LEAK=""
  for f in $SKILLS; do
    grep -q '^portability: universal' "$f" || continue
    # `https?://` excluded: a URL containing /docs/ (vkguide.dev/docs/…) is not a project path.
    h=$(grep -nE '(design/gdd|production/[a-z]|docs/[a-z]|\$DSH_UE_STUDIO_ROOT/agents/|\$DSH_UE_STUDIO_ROOT/docs/)' "$f" \
        | grep -vE 'https?://' \
        | grep -vE '本模板|本仓库|this template|if it has one|if the project keeps|verified|provenance|skill-portability' || true)
    [ -n "$h" ] && LEAK="$LEAK$(basename "$(dirname "$f")")"$'\n'
  done
  [ -z "$LEAK" ] && pass "no universal-tier skill depends on the studio doc tree" \
    || { fail "universal-tier skill(s) reaching into studio-only paths (mark optional or remove):"; printf '%s' "$LEAK" | list; }

  # agent-memory travels with $DSH_UE_STUDIO_ROOT/ but is inherently project-owned. Stale memory
  # does not fail loudly — it succeeds with another game's facts. Cross-check: if
  # type:project memories exist but this project's module name appears nowhere in
  # them, the memory belongs to some other project. Rules: $DSH_UE_STUDIO_ROOT/agent-memory/README.md
  MEM="$DSH_UE_STUDIO_ROOT/agent-memory"
  if [ -d "$MEM" ]; then
    # README.md documents the rule and quotes "type: project" — not a memory itself.
    PROJMEM=$(grep -rl "type: project" "$MEM" 2>/dev/null | grep -v '/README\.md$' || true)
    if [ -z "$PROJMEM" ]; then pass "agent-memory carries no project-scoped memory"
    else
      GM=""
      UP=$(ls -1 *.uproject 2>/dev/null | head -1)
      [ -n "$UP" ] && GM=$(tr -d '\r\n\t ' < "$UP" | grep -oE '"Modules":\[[^]]*\]' \
            | grep -oE '"Name":"[A-Za-z0-9_]+","Type":"Runtime"' | head -1 \
            | sed -E 's/.*"Name":"([A-Za-z0-9_]+)".*/\1/')
      if [ -z "$GM" ]; then info "no .uproject here — cannot cross-check agent-memory ownership"
      elif grep -rqi "$GM" "$MEM" 2>/dev/null; then
        pass "agent-memory matches this project ($GM)"
      else
        fail "agent-memory holds project-scoped memory that never mentions this project ($GM) — it belongs to another project. Clear it: see $MEM/README.md"
        printf '%s\n' "$PROJMEM" | list
      fi
    fi

    # Deleting the type:project files is step one; the MEMORY.md indexes that pointed at
    # them survive. A dangling index entry sends the agent to read a file that is not
    # there — and unlike the check above, it survives even when no project memory remains,
    # so gating only on type:project existence let a migrated repo pass while still
    # carrying the old project's index lines.
    DANGLE=""
    for idx in $(find "$MEM" -name MEMORY.md 2>/dev/null); do
      idir=$(dirname "$idx")
      while read -r t; do
        [ -z "$t" ] && continue
        [ -e "$idir/$t" ] || DANGLE="$DANGLE${idx#./} -> $t"$'\n'
      done < <(grep -oE '\]\([^)]+\.md\)' "$idx" 2>/dev/null | sed 's/^](//;s/)$//' | sort -u)
    done
    [ -z "$DANGLE" ] && pass "no dangling entries in agent-memory MEMORY.md indexes" \
      || { fail "MEMORY.md index points at deleted memory files:"; printf '%s' "$DANGLE" | list; }
  fi
fi

# ── 4. Engine path ───────────────────────────────────────────────────────────
if want engine; then
  head_ "Engine path & version pin"
  EP="$DSH_UE_STUDIO_ROOT/engine-reference/unreal/engine-path.local"
  # The pin is DERIVED, never hardcoded: project.yaml engine.version first,
  # then the Engine Version row of VERSION.md. A literal version here pinned
  # every project to whichever one this studio happened to use. The template
  # ships NOT PINNED (a multi-version studio), which yields an empty PIN.
  PIN=""
  if [ -f project.yaml ]; then
    PIN=$(sed -n '/^engine:/,/^[^ ]/p' project.yaml | grep -E '^[[:space:]]+version:' \
          | head -1 | sed -E 's/.*version:[[:space:]]*"?([0-9]+\.[0-9]+).*/\1/' | grep -E '^[0-9]+\.[0-9]+$' || true)
  fi
  if [ -z "$PIN" ] && [ -f $DSH_UE_STUDIO_ROOT/engine-reference/unreal/VERSION.md ]; then
    PIN=$(grep -E '\*\*Engine Version\*\*' $DSH_UE_STUDIO_ROOT/engine-reference/unreal/VERSION.md \
          | grep -oE '[0-9]+\.[0-9]+' | head -1 || true)
  fi
  if [ ! -f "$EP" ]; then
    # Unpinned = not configured yet. Still reported (never a silent pass), but a
    # fresh template is not broken for lacking a per-machine file.
    if [ -z "$PIN" ]; then
      warn "$EP missing and no engine version pinned — studio not configured yet: run /setup-engine, then '/learn-engine-api doctor'"
    else
      fail "$EP missing (project pins $PIN) — run '/learn-engine-api doctor'"
    fi
  else
    ROOT=$(grep -vE '^\s*#|^\s*$' "$EP" 2>/dev/null | head -1 | tr -d '\r' | sed 's/^[A-Za-z_]*=//;s/^"//;s/"$//')
    info "pinned: $ROOT"
    if [ ! -d "$ROOT" ]; then
      fail "engine root does not exist on this machine"
      info "Engine paths drift between machines and drives. Re-run '/learn-engine-api doctor'."
    else
      pass "engine root exists"
      BV="$ROOT/Engine/Build/Build.version"
      if [ -f "$BV" ]; then
        VER=$(grep -oE '"(Major|Minor)Version": *[0-9]+' "$BV" | grep -oE '[0-9]+$' | paste -sd. -)
        info "Build.version reports: $VER"
        if [ -z "$PIN" ]; then
          warn "no engine version pinned (project.yaml engine.version, VERSION.md) — cannot compare; run /setup-engine"
        elif [ "$VER" = "$PIN" ]; then pass "matches the $PIN pin"
        else fail "Build.version ($VER) != pinned $PIN — engine-API assertions may be wrong"; fi
      else warn "Build.version not found under the engine root"; fi
    fi
  fi
  # Only flag engine paths in *command* context. `verified: checked against D:\UnrealEngine`
  # is prescribed provenance (conventions §1) and must not be flagged — that was false
  # positive #2: it hit 21 skills, all of them correct.
  HC=$(grep -rlE '[A-Z]:\\(UnrealEngine|Program Files)[^`]*(\.bat|\.exe|RunUAT|-Project=)' \
       $DSH_UE_STUDIO_ROOT/skills $DSH_UE_STUDIO_ROOT/docs --include='*.md' 2>/dev/null | grep -v "$SELF" || true)
  [ -z "$HC" ] && pass "no hardcoded engine paths in executable commands" \
    || { warn "hardcoded engine path inside a command — resolve at runtime:"; printf '%s\n' "$HC" | list; }
fi

# ── 5. Hooks ─────────────────────────────────────────────────────────────────
if want hooks; then
  head_ "Hooks"
  if [ ! -d $DSH_UE_STUDIO_ROOT/hooks ]; then warn "$DSH_UE_STUDIO_ROOT/hooks/ not present"
  else
    pass "$(find $DSH_UE_STUDIO_ROOT/hooks -name '*.sh' | wc -l | tr -d ' ') hook script(s) present"
    BAD=""
    for h in $DSH_UE_STUDIO_ROOT/hooks/*.sh; do grep -q '^#!' <<<"$(head -1 "$h")" || BAD="$BAD $(basename "$h")"; done
    [ -z "$BAD" ] && pass "all hooks have a shebang" || fail "missing shebang:$BAD"
    if [ -f $DSH_UE_STUDIO_ROOT/settings.json ]; then
      MISSH=$(grep -oE '\$DSH_UE_STUDIO_ROOT/hooks/[A-Za-z0-9_-]+\.sh' $DSH_UE_STUDIO_ROOT/settings.json 2>/dev/null | sort -u \
              | while read -r r; do [ -e "$r" ] || printf '%s\n' "$r"; done)
      [ -z "$MISSH" ] && pass "every hook referenced by settings.json exists" \
        || { fail "settings.json references missing hook(s) — these silently no-op:"; printf '%s\n' "$MISSH" | list; }
    fi
  fi
fi

# ── 6. Registration drift ────────────────────────────────────────────────────
# skills-reference.md is the human-facing index of *slash commands*. It has never
# covered the ue-* knowledge skills — that is a known structural gap, reported once
# as a single line rather than ~70 lines of noise (false positive #3).
if want index; then
  head_ "Registration drift"
  REF="$DSH_UE_STUDIO_ROOT/docs/skills-reference.md"
  if [ ! -f "$REF" ]; then warn "$REF missing"
  else
    UNDOC=$(for f in $SKILLS; do
      n=$(basename "$(dirname "$f")")
      case "$n" in ue*) continue ;; esac
      grep -q -- "/$n\`" "$REF" || printf '%s\n' "$n"
    done)
    [ -z "$UNDOC" ] && pass "every slash-command skill is listed in skills-reference.md" \
      || { warn "slash-command skill(s) missing from skills-reference.md:"; printf '%s\n' "$UNDOC" | list; }
    UEN=$(for f in $SKILLS; do n=$(basename "$(dirname "$f")"); case "$n" in ue*) grep -q -- "/$n\`" "$REF" || printf '%s\n' "$n" ;; esac; done)
    [ -z "$UEN" ] && pass "every ue-* knowledge skill is listed in skills-reference.md" \
      || { warn "knowledge skill(s) missing from skills-reference.md:"; printf '%s\n' "$UEN" | list; }
  fi
  IDX="$DSH_UE_STUDIO_ROOT/docs/skills-index.json"
  if [ -f "$IDX" ]; then
    NI=$(grep -c '"name"' "$IDX" || true)
    [ "$NI" -eq "$NSKILLS" ] && pass "skills-index.json in sync ($NI entries)" \
      || fail "skills-index.json has $NI entries but $NSKILLS skills exist — regenerate via 'bash $DSH_UE_STUDIO_ROOT/skills/$SELF/gen-index.sh'"
  else info "skills-index.json not generated — run 'bash $DSH_UE_STUDIO_ROOT/skills/$SELF/gen-index.sh'"; fi
fi

# ── 7. Knowledge-skill routing ───────────────────────────────────────────────
# The ue-* skills carry no studio routing (portability contract), so their owner,
# consumers and dispatchers live in three other files that can drift apart:
# ue-skill-map.md (owner rows), the owner agent's "Unreal Knowledge Skills" table,
# and code-pipeline.md's Domain -> Skill Loading Table. The skill set is DERIVED
# from disk here — a new skill cannot escape the check by not being listed.
if want routing; then
  head_ "Knowledge-skill routing"
  MAPF="$DSH_UE_STUDIO_ROOT/docs/ue-skill-map.md"; CPF="$DSH_UE_STUDIO_ROOT/docs/code-pipeline.md"
  if [ ! -f "$MAPF" ] || [ ! -f "$CPF" ]; then
    fail "routing docs missing ($MAPF / $CPF) — routing NOT ASSESSED"
  else
    LOAD=$(sed -n '/^## Domain → Skill Loading Table/,/^Domain not covered here/p' "$CPF")
    NOROW=""; BADOWN=""; NOTAB=""; NOLOAD=""; UNVLOAD=""
    for f in $SKILLS; do
      n=$(basename "$(dirname "$f")")
      case "$n" in ue-*|ue5-*) ;; *) continue ;; esac
      ROW=$(grep -E "^\| \`/$n\`" "$MAPF" | head -1)
      if [ -z "$ROW" ]; then NOROW="$NOROW $n"; continue; fi
      OWN=$(printf '%s\n' "$ROW" | awk -F'|' '{print $4}' | tr -d '` ')
      if [ ! -f "$DSH_UE_STUDIO_ROOT/agents/$OWN.md" ]; then BADOWN="$BADOWN $n->$OWN"
      elif ! grep -qE "^\| \`/$n\`( ★| ☆| ⊘)? \| \*\*Owner\*\*" "$DSH_UE_STUDIO_ROOT/agents/$OWN.md"; then NOTAB="$NOTAB $n->$OWN"; fi
      if grep -qE '^[[:space:]]+engine:[[:space:]]*UNVERIFIED' <<<"$(sed -n '/^---$/,/^---$/p' "$f")"; then
        grep -qE "^\|.*\`$n\`" <<<"$LOAD" && UNVLOAD="$UNVLOAD $n"
      else
        grep -q "\`$n\`" <<<"$LOAD" || NOLOAD="$NOLOAD $n"
      fi
    done
    [ -z "$NOROW" ] && pass "every knowledge skill has a row in ue-skill-map.md" \
      || { fail "knowledge skill(s) with no owner row in $MAPF:"; printf '%s\n' $NOROW | list; }
    [ -z "$BADOWN" ] && pass "every owner named in the map is an existing agent" \
      || { fail "owner is not an agent file:"; printf '%s\n' $BADOWN | list; }
    [ -z "$NOTAB" ] && pass "every owner lists its skills in its Unreal Knowledge Skills table" \
      || { warn "owner agent's table does not list the skill (skill->owner):"; printf '%s\n' $NOTAB | list; }
    [ -z "$NOLOAD" ] && pass "every verified knowledge skill is reachable from the code-pipeline loading table" \
      || { warn "verified skill(s) /dev-story cannot select (absent from the loading table and its by-design note):"; printf '%s\n' $NOLOAD | list; }
    [ -z "$UNVLOAD" ] && pass "no engine: UNVERIFIED skill sits in the loading table" \
      || { fail "engine: UNVERIFIED skill(s) in the loading table (code-pipeline.md forbids it):"; printf '%s\n' $UNVLOAD | list; }
    # Lyra baseline (code-pipeline.md § Lyra baseline): the architecture is always Lyra
    # (★), then Lyra + GAS (☆); ⊘ skills are reference only. In every loading-table row
    # that offers a ★, ☆ or ⊘ skill, the first skill listed must be ★ — /dev-story takes
    # rows in order under a cap of three, so order IS priority. All three sets are
    # DERIVED from the map's markers, never listed here.
    mapset() { grep -oE "^\| \`/[a-z0-9-]+\` $1" "$MAPF" | sed -E 's/^\| `\///; s/` .*$//' | tr '\n' ' '; }
    LYRA=$(mapset '★'); LGAS=$(mapset '☆'); LREF=$(mapset '⊘')
    if [ -z "$LYRA" ]; then
      fail "no ★ Lyra-layer rows in $MAPF — Lyra baseline ordering NOT ASSESSED"
    else
      [ -n "$LGAS" ] || fail "no ☆ Lyra + GAS rows in $MAPF — layer-2 ordering NOT ASSESSED"
      NOTFIRST=""
      while IFS= read -r row; do
        col=$(printf '%s' "$row" | awk -F'|' '{print $3}')
        sks=$(printf '%s' "$col" | grep -oE '`ue5?-[a-z0-9-]+`' | tr -d '`')
        hit=""
        for k in $sks; do case " $LYRA $LGAS $LREF " in *" $k "*) hit=1 ;; esac; done
        [ -n "$hit" ] || continue
        first=$(printf '%s\n' $sks | head -1)
        case " $LYRA " in *" $first "*) ;; *) NOTFIRST="$NOTFIRST $first" ;; esac
      done < <(printf '%s\n' "$LOAD" | grep -E '^\| ' | grep -vE '^\| Domain \|')
      [ -z "$NOTFIRST" ] && pass "Lyra baseline: every loading-table row offering a ★/☆/⊘ skill lists a ★ skill first" \
        || { fail "loading-table row(s) offer a Lyra, GAS or reference skill but do not list a ★ Lyra skill first (first listed):"; printf '%s\n' $NOTFIRST | list; }
    fi
    GHOST=$(grep -oE '^\| `/(ue5?-[a-z0-9-]+)`' "$MAPF" | sed -E 's/^\| `\///;s/`$//' | while read -r n; do [ -d "$DSH_UE_STUDIO_ROOT/skills/$n" ] || printf '%s\n' "$n"; done)
    [ -z "$GHOST" ] && pass "no map row names a skill that is not on disk" \
      || { fail "map row(s) for skills that do not exist:"; printf '%s\n' "$GHOST" | list; }
  fi
fi

# ── 7b. Command wiring (skill <-> agent <-> MCP) ─────────────────────────────
# The knowledge skills route through ue-skill-map.md (section 7). Everything else —
# the workflow commands, the agents and the MCP channels — routes through
# workflow-skill-map.md, and nothing may stand alone: every command has an owner
# agent it actually names, every agent is reached by a command, every MCP channel has
# a skill and an agent. Every set here is DERIVED from disk (skill dirs, agent files,
# setup-mcp.sh's own command list); the map is checked against it, never trusted.
if want wiring; then
  head_ "Command wiring (skill ↔ agent ↔ MCP)"
  WMAP="$DSH_UE_STUDIO_ROOT/docs/workflow-skill-map.md"
  if [ ! -f "$WMAP" ]; then
    fail "$WMAP missing — command wiring NOT ASSESSED"
  else
    ROWS=$(awk '/^## MCP channels/{exit} {print}' "$WMAP" | grep -E '^\| `/[a-z0-9-]+` \| [a-z?]+ \| `[a-z0-9-]+` \|')
    MROWS=$(sed -n '/^## MCP channels/,$p' "$WMAP" | grep -E '^\| `[a-z0-9-]+` \|')
    if [ -z "$ROWS" ]; then
      fail "no command rows parsed from $WMAP — command wiring NOT ASSESSED"
    else
      col() { printf '%s\n' "$ROWS" | grep -E "^\| \`/$1\` \|" | head -1 | awk -F'|' -v c="$2" '{print $c}'; }
      NOROW=""; BADOWN=""; NOCALL=""; NOTOOL=""
      for f in $SKILLS; do
        n=$(basename "$(dirname "$f")")
        case "$n" in ue-*|ue5-*) continue ;; esac
        if ! grep -qE "^\| \`/$n\` \|" <<<"$ROWS"; then NOROW="$NOROW $n"; continue; fi
        own=$(col "$n" 4 | tr -d ' `')
        tier=$(sed -n '/^---$/,/^---$/p' "$f" | grep -m1 '^portability:' | sed -E 's/^portability:[[:space:]]*//')
        [ -f "$DSH_UE_STUDIO_ROOT/agents/$own.md" ] || { BADOWN="$BADOWN $n->$own"; continue; }
        # A studio command must name its owner in its own files (spawn, gate, brief or
        # handoff). pipeline/universal tiers may not name studio agents (skill-portability.md).
        # Read from the files, not the map's Agents column — a stale column must not mask it.
        if [ "$tier" = studio ]; then
          gates=$(grep -rhoE 'director-gates/[a-z0-9-]+\.md' "$DSH_UE_STUDIO_ROOT/skills/$n" 2>/dev/null | sort -u | sed 's|^|$DSH_UE_STUDIO_ROOT/docs/|' | while read -r g; do [ -f "$g" ] && printf '%s\n' "$g"; done)
          # shellcheck disable=SC2086
          grep -rqE "\`$own\`|subagent_type:? *$own([^a-z0-9-]|\$)" "$DSH_UE_STUDIO_ROOT/skills/$n" $gates 2>/dev/null || NOCALL="$NOCALL $n->$own"
        fi
        # Anything that spawns via `Agent` must be allowed to.
        # (Here-string, not a pipe: see the pipefail note at the top of this file.)
        if grep -rqF 'via `Agent`' "$DSH_UE_STUDIO_ROOT/skills/$n" --include='*.md' 2>/dev/null; then
          at=$(sed -n '/^allowed-tools:/{p;q;}' "$f")
          grep -qE '(:|,)[[:space:]]*Agent[[:space:]]*(,|$)' <<<"$at" || NOTOOL="$NOTOOL $n"
        fi
      done
      [ -z "$NOROW" ] && pass "every workflow command has a row in workflow-skill-map.md" \
        || { fail "workflow command(s) with no row (add one with an owner, then run gen-wiring.sh):"; printf '%s\n' $NOROW | list; }
      GHOST=$(printf '%s\n' "$ROWS" | grep -oE '^\| `/[a-z0-9-]+`' | sed -E 's/^\| `\///; s/`$//' | while read -r n; do [ -f "$DSH_UE_STUDIO_ROOT/skills/$n/SKILL.md" ] || printf '%s\n' "$n"; done)
      [ -z "$GHOST" ] && pass "no map row names a command that is not on disk" \
        || { fail "map row(s) for commands that do not exist:"; printf '%s\n' "$GHOST" | list; }
      [ -z "$BADOWN" ] && pass "every command owner is an existing agent" \
        || { fail "owner is not an agent file:"; printf '%s\n' $BADOWN | list; }
      [ -z "$NOCALL" ] && pass "every studio command names its owner agent (spawn, gate, brief or Agent handoff)" \
        || { fail "studio command(s) that never reach their owner — add an '## Agent handoff' section:"; printf '%s\n' $NOCALL | list; }
      [ -z "$NOTOOL" ] && pass "every command that spawns via \`Agent\` has Agent in allowed-tools" \
        || { fail "command(s) that spawn via \`Agent\` without Agent in allowed-tools:"; printf '%s\n' $NOTOOL | list; }
      REACHED=" $(printf '%s\n' "$ROWS" | awk -F'|' '{print $4, $5}' | tr -d '`,') "
      LONE=""
      for a in $DSH_UE_STUDIO_ROOT/agents/*.md; do a=$(basename "$a" .md); case "$REACHED" in *" $a "*) ;; *) LONE="$LONE $a" ;; esac; done
      [ -z "$LONE" ] && pass "every agent is reached by at least one command" \
        || { fail "agent(s) no command owns or routes to:"; printf '%s\n' $LONE | list; }
    fi
    # MCP: the channels setup-mcp.sh can turn on are derived from its own dispatch
    # (status, remove and install are meta-commands over those channels, not channels).
    SETUP=$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh
    if [ ! -f "$SETUP" ]; then
      fail "$SETUP missing — MCP channel coverage NOT ASSESSED"
    elif [ -z "$MROWS" ]; then
      fail "no rows under § MCP channels in $WMAP — MCP wiring NOT ASSESSED"
    else
      CH=$(sed -n '/^case "\$CMD" in/,/^esac/p' "$SETUP" | grep -oE '^[[:space:]]+[a-z][a-z|-]*\)' | tr -d ' )' | cut -d'|' -f1 | grep -vxE 'status|remove|install')
      [ -n "$CH" ] || fail "parsed no channel from $SETUP's case \"\$CMD\" block — MCP channel coverage NOT ASSESSED"
      NOCH=""; for c in $CH; do grep -qE "^\| \`$c\` \|" <<<"$MROWS" || NOCH="$NOCH $c"; done
      [ -n "$CH" ] && { [ -z "$NOCH" ] && pass "every channel setup-mcp.sh can turn on has an MCP row ($(printf '%s' "$CH" | tr '\n' ' '))" \
        || { fail "setup-mcp.sh channel(s) with no row under § MCP channels:"; printf '%s\n' $NOCH | list; }; }
      MBAD=""
      while IFS= read -r r; do
        id=$(printf '%s' "$r" | awk -F'|' '{print $2}' | tr -d ' `')
        sk=$(printf '%s' "$r" | awk -F'|' '{print $5}' | grep -oE '`/[a-z0-9-]+`' | tr -d '`/')
        ag=$(printf '%s' "$r" | awk -F'|' '{print $6}' | grep -oE '`[a-z0-9-]+`' | tr -d '`')
        [ -n "$sk" ] || MBAD="$MBAD $id(no-skill)"
        [ -n "$ag" ] || MBAD="$MBAD $id(no-agent)"
        for s in $sk; do [ -d "$DSH_UE_STUDIO_ROOT/skills/$s" ] || MBAD="$MBAD $id(skill:$s)"; done
        for a in $ag; do [ -f "$DSH_UE_STUDIO_ROOT/agents/$a.md" ] || MBAD="$MBAD $id(agent:$a)"; done
      done <<< "$MROWS"
      [ -z "$MBAD" ] && pass "every MCP channel has at least one skill and one agent, all on disk" \
        || { fail "MCP channel(s) standing alone or naming missing files:"; printf '%s\n' $MBAD | list; }
    fi
    # Derived columns and the agents' Studio Commands sections: the generator is the check.
    GW=$(bash $DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-wiring.sh --check 2>&1); GRC=$?
    case "$GRC" in
      0) pass "derived columns and every agent's Studio Commands section in sync (gen-wiring.sh --check)" ;;
      1) fail "wiring drift — run 'bash $DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-wiring.sh' and review the diff:"
         printf '%s\n' "$GW" | grep '^would change' | list ;;
      *) fail "gen-wiring.sh could not run (exit $GRC) — derived-column check NOT ASSESSED:"; printf '%s\n' "$GW" | head -3 | list ;;
    esac
  fi
fi

# ── 8. Auto-invoke mode ──────────────────────────────────────────────────────
# ue-skill-map.md § "How a knowledge skill reaches the work": every skill loads
# itself when the work matches, in the main session and inside every agent. That
# holds only while (a) no skill opts out of model invocation, (b) every agent can
# call the Skill tool, and (c) every description survives the listing budget —
# over budget, DeepSeek Harness drops the descriptions of the least-used skills
# without any error. All three sets are derived from disk, never listed.
if want autoinvoke; then
  head_ "Auto-invoke mode"
  DMI=$(grep -lE '^disable-model-invocation:[[:space:]]*true' $SKILLS 2>/dev/null | sed 's|$DSH_UE_STUDIO_ROOT/skills/||;s|/SKILL.md||' || true)
  [ -z "$DMI" ] && pass "no skill opts out of model invocation" \
    || { fail "skill(s) with disable-model-invocation: true (auto-invoke mode forbids it):"; printf '%s\n' "$DMI" | list; }
  NOSK=""
  for a in $DSH_UE_STUDIO_ROOT/agents/*.md; do
    [ -f "$a" ] || continue
    t=$(sed -n '/^---$/,/^---$/p' "$a" | grep -m1 '^tools:' || true)
    [ -z "$t" ] && continue   # no tools: line = inherits every tool, Skill included
    grep -qE '(:|,)[[:space:]]*Skill([[:space:]]*,|[[:space:]]*$)' <<<"$t" || NOSK="$NOSK $(basename "$a" .md)"
  done
  [ -z "$NOSK" ] && pass "every agent carries the Skill tool" \
    || { fail "agent(s) whose tools: list omits Skill (they cannot load skills themselves):"; printf '%s\n' $NOSK | list; }
  # Character counts need a UTF-8 locale: under LC_ALL=C a CJK trigger counts
  # three times. Without one, say so — the numbers become an upper bound.
  if [ "$(printf 'é' | LC_ALL=C.UTF-8 wc -m 2>/dev/null | tr -d ' ')" = 1 ]; then CL=C.UTF-8; UNIT=chars
  else CL=C; UNIT="bytes (no UTF-8 locale — upper bound)"; fi
  CAP=320; LONG=""; TOTAL=0
  for f in $SKILLS; do
    d=$(sed -n '/^---$/,/^---$/p' "$f" | grep -m1 '^description:' | sed -E 's/^description:[[:space:]]*//; s/^"//; s/"$//')
    n=$(basename "$(dirname "$f")")
    len=$(printf '%s' "$d" | LC_ALL=$CL wc -m | tr -d ' ')
    TOTAL=$((TOTAL + len + ${#n} + 4))
    [ "$len" -gt "$CAP" ] && LONG="$LONG $n($len)"
  done
  [ -z "$LONG" ] && pass "every description is ≤ $CAP $UNIT (skill-authoring-conventions §0)" \
    || { warn "description(s) over $CAP $UNIT — trim to the triggers:"; printf '%s\n' $LONG | list; }
  FRAC=$(grep -oE '"skillListingBudgetFraction"[[:space:]]*:[[:space:]]*[0-9.]+' $DSH_UE_STUDIO_ROOT/settings.json 2>/dev/null | grep -oE '[0-9.]+$' || true)
  [ -z "$FRAC" ] && { warn "skillListingBudgetFraction not set in $DSH_UE_STUDIO_ROOT/settings.json — default 1% of context; see ue-skill-map.md"; FRAC=0.01; }
  # Budget estimate for the smallest common window (200k tokens) at ~3 chars per
  # token. An estimate, stated as one: /doctor inside DeepSeek Harness reports the real figure.
  BUDGET=$(awk -v f="$FRAC" 'BEGIN { printf "%d", f * 200000 * 3 }')
  info "listing: $TOTAL $UNIT across $NSKILLS project skills; est. budget at fraction $FRAC on a 200k window: $BUDGET chars"
  [ "$TOTAL" -le "$BUDGET" ] && pass "project skill listing fits the estimated budget" \
    || warn "project skill listing ($TOTAL) exceeds the estimated budget ($BUDGET) — descriptions of rarely used skills will be dropped; trim descriptions or raise skillListingBudgetFraction"
fi

# ── Lyra template ────────────────────────────────────────────────────────────
# Route B writes Lyra from the studio's own template ($DSH_UE_STUDIO_ROOT/docs/lyra-source-resolution.md).
# It rots two ways: a manifest entry with no file (or a file no entry renders), and Epic
# source pasted in — the repo must never carry Lyra code (Unreal Engine EULA). The covered
# set is the template tree itself, read through the renderer, never a list kept here.
if want lyra; then
  head_ "Lyra template"
  LT=$DSH_UE_STUDIO_ROOT/skills/lyra-bootstrap
  if [ ! -f "$LT/templates/manifest.yaml" ] || [ ! -f "$LT/render-template.sh" ]; then
    fail "Lyra template or renderer missing under $LT — /lyra-bootstrap cannot write route B"
  else
    ROUT=$(bash "$LT/render-template.sh" --project . --module DoctorProbe --prefix DP --dry-run 2>&1); RC=$?
    BROKEN=$(printf '%s\n' "$ROUT" | grep -E '^(missing-template|unlisted)' | sed 's/\t/  /')
    NREND=$(printf '%s\n' "$ROUT" | grep -c '^would-write' || true)
    if [ "$RC" -ne 0 ]; then
      fail "render-template.sh could not run (exit $RC) — the manifest check did not happen:"
      printf '%s\n' "$ROUT" | head -5 | list
    elif [ -n "$BROKEN" ]; then
      fail "template manifest and files disagree:"; printf '%s\n' "$BROKEN" | list
    elif [ "$NREND" -eq 0 ]; then
      fail "the renderer listed no template file — the manifest parse found nothing to check"
    else
      pass "template manifest and files agree ($NREND files render)"
    fi
  fi
  EPIC=$(grep -rlE 'Copyright Epic Games' "$LT/templates" 2>/dev/null || true)
  [ -z "$EPIC" ] && pass "no Epic copyright header under the template" \
    || { fail "Epic source under the template (the template must be studio-written; EULA):"; printf '%s\n' "$EPIC" | list; }
  NOPROV=$(find "$LT/templates/plugins" "$LT/templates/module" -type f \( -name '*.h' -o -name '*.cpp' -o -name '*.cs' \) 2>/dev/null \
           | while read -r f; do grep -q 'CCGS minimal Lyra template' <<<"$(head -1 "$f")" || printf '%s\n' "$f"; done)
  [ -z "$NOPROV" ] && pass "every template source file carries the CCGS provenance line" \
    || { warn "template source file(s) without the CCGS provenance first line:"; printf '%s\n' "$NOPROV" | list; }
fi

printf '\n\033[1m── Summary ──\033[0m\n'
printf '  skills: %s   FAIL: %s   WARN: %s\n' "$NSKILLS" "$FAILS" "$WARNS"
if [ "$FAILS" -gt 0 ]; then printf '  \033[31mFAIL present — fix before relying on the agent layer.\033[0m\n'; exit 1; fi
printf '  \033[32mNo blocking failures.\033[0m\n'; exit 0
