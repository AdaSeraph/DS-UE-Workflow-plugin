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

# DSH standalone PostToolUse guardrail: Advises running skill-test after skill file changes
# Fires when any file inside a project's skills/ directory is written or edited.
#
# Exit behavior:
#   exit 0 = advisory only (non-blocking)
#
# Input schema (PostToolUse for Write|Edit):
# { "tool_name": "Write", "tool_input": { "file_path": "...", "content": "..." } }

INPUT=$(cat)

# Parse file path -- use jq if available, fall back to grep
if command -v jq >/dev/null 2>&1; then
    FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')
else
    FILE_PATH=$(echo "$INPUT" | grep -oE '"file_path"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | sed 's/"file_path"[[:space:]]*:[[:space:]]*"//;s/"$//')
fi

# Normalize path separators (Windows backslash to forward slash).
#
# TWO rules, and the order matters. The hook input is JSON, so a Windows path
# arrives escaped: "C:\\Users\\x". jq unescapes it to a single backslash, but
# the grep fallback CANNOT -- it hands back the raw two-character `\\`. A
# single `s|\\|/|g` then turns each of those into its own slash, producing
# `skills//help//SKILL.md`, which no path test below matches. The hook
# went silent on every Windows edit whenever jq was absent -- and jq is absent
# on a stock Windows Git Bash, which is this project's primary platform.
#
# Rule 1 collapses the escaped pair to one slash; rule 2 handles an already
# unescaped separator (the jq path, or a POSIX caller). Running both is safe
# for either input because rule 1 finds nothing to do on unescaped text.
FILE_PATH=$(printf '%s' "$FILE_PATH" | sed 's|\\\\|/|g; s|\\|/|g')

# Make the path project-relative, as validate-assets.sh does. Callers may send
# it ABSOLUTE, and a match on `/skills/` anywhere in it could fire on a user
# global skills directory outside the project. Strip the project root; a path
# still absolute is outside the project.
_VS_ROOT=$(pwd); _VS_ROOT_W=$(pwd -W 2>/dev/null || printf '%s' "$_VS_ROOT")
shopt -s nocasematch
case "$FILE_PATH" in
    "$_VS_ROOT"/*)   REL_PATH="${FILE_PATH:${#_VS_ROOT}+1}" ;;
    "$_VS_ROOT_W"/*) REL_PATH="${FILE_PATH:${#_VS_ROOT_W}+1}" ;;
    /*|[A-Za-z]:/*)  exit 0 ;;
    *)               REL_PATH="${FILE_PATH#./}" ;;
esac
shopt -u nocasematch

# Only act on files inside this project's skills/
case "$REL_PATH" in
    skills/*) ;;
    *) exit 0 ;;
esac

# Extract skill name from path (skills/[skill-name]/SKILL.md)
SKILL_NAME=$(echo "$REL_PATH" | grep -oE '^skills/[^/]+' | sed 's|^skills/||')

if [ -z "$SKILL_NAME" ]; then
    exit 0
fi

# Advisory, so exit 0 -- and therefore hook JSON, not stderr, which on exit 0
# reaches the debug log only. See hook_warn in yaml-helper.sh.
_VS_MSG="Skill modified: $SKILL_NAME. Run /skill-test static $SKILL_NAME to validate structural compliance."
[ -f "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh" ] && . "$DSH_STUDIO_ROOT/hooks/yaml-helper.sh" 2>/dev/null
if command -v hook_warn >/dev/null 2>&1; then
    hook_warn PostToolUse "$_VS_MSG"
else
    printf '%s\n' "$_VS_MSG" >&2
fi

exit 0
