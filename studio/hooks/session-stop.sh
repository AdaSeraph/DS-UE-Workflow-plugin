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

# DSH standalone Stop guardrail: Log session summary when a turn finishes
# Records what was worked on for audit trail and sprint tracking
#
# Registered with "async": true: it only writes files, so the turn does not
# wait for it. Two consequences: this standalone runner does not enforce a built-in timeout, and
# in non-interactive runs it is cancelled if still running at teardown, so a headless
# run's last archive can be cut short. Two firings can overlap; the hash guards
# below then append a duplicate at worst, never lose an entry.

# features.session_state: off => this hook is a no-op. Default `on`; see
# session_state_enabled() in yaml-helper.sh.
if [ -f "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh" ]; then
    . "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh"
    session_state_enabled || exit 0
fi

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
SESSION_LOG_DIR="production/session-logs"

mkdir -p "$SESSION_LOG_DIR" 2>/dev/null

# Log recent git activity from this session (check up to 8 hours for long sessions)
RECENT_COMMITS=$(git log --oneline --since="8 hours ago" 2>/dev/null)
MODIFIED_FILES=$(git diff --name-only 2>/dev/null)

# --- Archive active session state on shutdown (do NOT delete) ---
# active.md persists across clean exits so multi-session recovery works.
# It is only valid to delete active.md manually or when explicitly superseded.
# APPEND ONLY WHEN THE CONTENT CHANGED.
#
# The Stop hook fires once per RESPONSE, not once per session. Appending
# unconditionally in the two blocks below would write the whole of active.md on
# every turn of a long session, and session-logs/ is gitignored, so nothing
# would surface the growth. It compounds: the larger active.md gets, the more
# each firing appends -- and rotate-session-state.sh caps active.md precisely
# because it grows, so a log accumulating full copies of it needs a guard too.
#
# Content hash, not mtime: an editor that rewrites a file unchanged would
# otherwise re-archive it. Same reasoning and same tool as review-receipts.sh --
# git hash-object is content-addressed and git is already called above.
#
# A hash that cannot be computed archives ANYWAY. For an audit trail the safe
# failure direction is a duplicate entry, never a lost one.
STATE_FILE="production/session-state/active.md"
STATE_HASH_FILE="$SESSION_LOG_DIR/.active-state.hash"
if [ -f "$STATE_FILE" ]; then
    STATE_HASH=$(git hash-object -- "$STATE_FILE" 2>/dev/null)
    if [ -z "$STATE_HASH" ] || [ "$STATE_HASH" != "$(cat "$STATE_HASH_FILE" 2>/dev/null)" ]; then
        {
            echo "## Archived Session State: $TIMESTAMP"
            cat "$STATE_FILE"
            echo "---"
            echo ""
        } >> "$SESSION_LOG_DIR/session-log.md" 2>/dev/null
        [ -n "$STATE_HASH" ] && printf '%s\n' "$STATE_HASH" > "$STATE_HASH_FILE" 2>/dev/null
    fi
fi

SUMMARY_HASH_FILE="$SESSION_LOG_DIR/.session-end.hash"
if [ -n "$RECENT_COMMITS" ] || [ -n "$MODIFIED_FILES" ]; then
    # Hash the CONTENT, not the rendered block: the block carries $TIMESTAMP,
    # which differs every firing and would defeat the comparison entirely.
    SUMMARY_HASH=$(printf '%s\n---\n%s' "$RECENT_COMMITS" "$MODIFIED_FILES" \
                   | git hash-object --stdin 2>/dev/null)
    if [ -z "$SUMMARY_HASH" ] || [ "$SUMMARY_HASH" != "$(cat "$SUMMARY_HASH_FILE" 2>/dev/null)" ]; then
        {
            echo "## Session End: $TIMESTAMP"
            if [ -n "$RECENT_COMMITS" ]; then
                echo "### Commits"
                echo "$RECENT_COMMITS"
            fi
            if [ -n "$MODIFIED_FILES" ]; then
                echo "### Uncommitted Changes"
                echo "$MODIFIED_FILES"
            fi
            echo "---"
            echo ""
        } >> "$SESSION_LOG_DIR/session-log.md" 2>/dev/null
        [ -n "$SUMMARY_HASH" ] && printf '%s\n' "$SUMMARY_HASH" > "$SUMMARY_HASH_FILE" 2>/dev/null
    fi
fi

# --- Subagent spawn tally (cost visibility) ---
# log-agent.sh has always written per-spawn records that nothing read, so the
# framework's dominant cost was invisible to the user. This turns those records
# into a running count.
#
# Ordering matters: everything above runs BEFORE stdin is touched. Stop hooks
# are piped JSON, but if stdin were ever absent the read would block -- and
# this standalone runner enforces no built-in timeout on an async hook, so only `timeout 2` below
# bounds it. The state archive above must not wait on that. Read last, fail
# silent.
AUDIT_LOG="$SESSION_LOG_DIR/agent-audit.log"

if [ ! -t 0 ] && [ -f "$AUDIT_LOG" ]; then
    if command -v timeout >/dev/null 2>&1; then
        INPUT=$(timeout 2 cat 2>/dev/null)
    else
        INPUT=$(cat 2>/dev/null)
    fi

    if command -v jq >/dev/null 2>&1; then
        SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // ""' 2>/dev/null)
    else
        SESSION_ID=$(echo "$INPUT" | grep -oE '"session_id"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | sed 's/"session_id"[[:space:]]*:[[:space:]]*"//;s/"$//')
    fi

    # No session id means no honest per-session number. Report nothing rather
    # than a total that silently spans every session in the log.
    if [ -n "$SESSION_ID" ] && [ "$SESSION_ID" != "unknown" ] && [ "$SESSION_ID" != "null" ]; then
        SPAWN_LINES=$(grep -F " | $SESSION_ID | Agent invoked: " "$AUDIT_LOG" 2>/dev/null)
        SPAWN_COUNT=$(printf '%s' "$SPAWN_LINES" | grep -c . 2>/dev/null)
        [ -z "$SPAWN_COUNT" ] && SPAWN_COUNT=0

        if [ "$SPAWN_COUNT" -gt 0 ]; then
            BREAKDOWN=$(printf '%s\n' "$SPAWN_LINES" \
                | sed 's/.*Agent invoked: //' \
                | sort | uniq -c | sort -rn)

            {
                echo "# Session Subagent Cost"
                echo ""
                echo "**Session:** \`$SESSION_ID\`  "
                echo "**Updated:** $TIMESTAMP"
                echo ""
                echo "Subagent spawns this session: **$SPAWN_COUNT**"
                echo ""
                echo "| Agent | Spawns |"
                echo "|-------|--------|"
                printf '%s\n' "$BREAKDOWN" | while read -r count name; do
                    [ -z "$name" ] && continue
                    echo "| $name | $count |"
                done
                echo ""
                echo "Each spawn is a fresh context window that re-reads its own inputs."
                echo "To reduce this: lower \`modes.review_mode\` (\`/settings modes.review_mode=solo\`)"
                echo "or \`modes.rigor\` (\`/settings modes.rigor=minimal\`)."
            } > "$SESSION_LOG_DIR/session-cost.md" 2>/dev/null
            # No echo: a Stop hook's stdout reaches only the debug log, and
            # this hook runs async, so nothing would ever read it.
        fi
    fi
fi

exit 0
