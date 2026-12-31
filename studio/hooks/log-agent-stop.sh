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

# DSH standalone SubagentStop guardrail: Log agent completion for audit trail
# Tracks when agents finish and their outcome
#
# Input schema (SubagentStop) — DSH standalone guardrail payload format:
# { "session_id": "...", "agent_id": "agent-abc123", "agent_type": "Explore",
#   "agent_transcript_path": "...", "last_assistant_message": "...", ... }
#
# The agent name is in `agent_type`, NOT `agent_name`. Reading `.agent_name`
# returns null on every invocation, so the fallback "unknown" is always used
# and the audit trail captures nothing useful.

# features.session_state: off => no audit trail. Default `on`; see
# session_state_enabled() in yaml-helper.sh.
if [ -f "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh" ]; then
    . "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh"
    session_state_enabled || exit 0
fi

INPUT=$(cat)

# SubagentStop also fires when DSH internal helper agents finish (prompt
# suggestions, /btw side questions). Those arrive with agent_type set to an
# empty string -- not a CCGS spawn, and each one was logged as "unknown". A
# MISSING agent_type is different and still logs as "unknown" below.
if printf '%s' "$INPUT" | grep -qE '"agent_type"[[:space:]]*:[[:space:]]*""'; then
    exit 0
fi

# Parse agent name -- use jq if available, fall back to grep
if command -v jq >/dev/null 2>&1; then
    AGENT_NAME=$(echo "$INPUT" | jq -r '.agent_type // "unknown"' 2>/dev/null)
else
    AGENT_NAME=$(echo "$INPUT" | grep -oE '"agent_type"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | sed 's/"agent_type"[[:space:]]*:[[:space:]]*"//;s/"$//')
fi
# OUTSIDE the branch, like SESSION_ID below. jq's `// "unknown"` substitutes for
# null and false but NOT for an empty string, so the jq path could emit a record
# with no agent name at all while the grep path guarded against it. One guard,
# both paths.
[ -z "$AGENT_NAME" ] && AGENT_NAME="unknown"

# Parse session id -- keeps the completion record in the same three-field shape
# as log-agent.sh so both sides of a spawn belong to an identifiable session.
if command -v jq >/dev/null 2>&1; then
    SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // "unknown"' 2>/dev/null)
else
    SESSION_ID=$(echo "$INPUT" | grep -oE '"session_id"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | sed 's/"session_id"[[:space:]]*:[[:space:]]*"//;s/"$//')
fi
[ -z "$SESSION_ID" ] && SESSION_ID="unknown"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
SESSION_LOG_DIR="production/session-logs"

mkdir -p "$SESSION_LOG_DIR" 2>/dev/null

echo "$TIMESTAMP | $SESSION_ID | Agent completed: $AGENT_NAME" >> "$SESSION_LOG_DIR/agent-audit.log" 2>/dev/null

exit 0
