#!/usr/bin/env bash

# PreToolUse guard for AnimLoco editor and build commands.
# This hook deliberately uses grep, awk, and sed only so Git Bash can run it
# before Node, Python, or jq is available.

INPUT=$(cat)
case "$INPUT" in
  *'"tool_input"'*'"command"'*) ;;
  *) exit 0 ;;
esac

COMMAND=$(printf '%s\n' "$INPUT" \
  | LC_ALL=C grep -oE '"command"[[:space:]]*:[[:space:]]*"(\\.|[^"\\])*"' \
  | head -1 \
  | LC_ALL=C sed 's/^"command"[[:space:]]*:[[:space:]]*"//; s/"$//' \
  | LC_ALL=C awk '{ gsub(/\\\\/, "\\001"); gsub(/\\n/, " "); gsub(/\\t/, " "); gsub(/\\"/, "\""); gsub(/\\001/, "\\\\"); print }')
[ -n "$COMMAND" ] || exit 0

block() {
  printf 'AnimLoco MCP guard blocked this command: %s\n' "$1" >&2
  exit 2
}

# Module-scoped builds keep the Unreal build mutex and avoid an accidental full
# engine relink. Both modules and the two safety flags are required.
case "$COMMAND" in
  *Build.bat*|*RunUAT*BuildPlugin*|*safe_ubt_build.py*)
    case "$COMMAND" in *-Module=AnimBuildRuntime*) ;; *) block "build must include -Module=AnimBuildRuntime" ;; esac
    case "$COMMAND" in *-Module=AnimBuildEditor*) ;; *) block "build must include -Module=AnimBuildEditor" ;; esac
    case "$COMMAND" in *-WaitMutex*) ;; *) block "build must include -WaitMutex" ;; esac
    case "$COMMAND" in *-NoHotReloadFromIDE*) ;; *) block "build must include -NoHotReloadFromIDE" ;; esac
    ;;
esac

# Only the editor started for this workflow may be stopped. A broad taskkill or
# Stop-Process against UnrealEditor can terminate another project's editor.
case "$COMMAND" in
  *UnrealEditor*taskkill*|*taskkill*UnrealEditor*|*UnrealEditor*Stop-Process*|*Stop-Process*UnrealEditor*)
    case "$COMMAND" in *ModelContextProtocolPort=8017*) ;; *) block "stop UnrealEditor by the exact -ModelContextProtocolPort=8017 command line" ;; esac
    ;;
esac

# The AnimLoco MCP server is deliberately isolated to port 8017.
if printf '%s\n' "$COMMAND" | grep -qE 'ModelContextProtocolPort=[0-9]+'; then
  PORT=$(printf '%s\n' "$COMMAND" | sed -nE 's/.*ModelContextProtocolPort=([0-9]+).*/\1/p' | head -1)
  [ "$PORT" = 8017 ] || block "MCP editor commands must use port 8017 (found $PORT)"
fi

exit 0
