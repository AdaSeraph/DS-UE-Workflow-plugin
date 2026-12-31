#!/usr/bin/env python3
"""Convert upstream .claude/hooks and .claude/scripts to standalone DSH CLI trees.

Public interface (invoked by scripts/build.py):
  convert_hooks(studio_root: Path, snapshot_root: Path) -> dict
  convert_scripts(studio_root: Path, snapshot_root: Path) -> dict
"""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

DSH_HOOK_PREAMBLE = """\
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
[ -n "$PROJECT_ROOT" ] && cd "$PROJECT_ROOT" 2>/dev/null || true"""

DSH_DETECT_GAPS_CHECKS_0E_0F = """\
# --- Check 0e: Unreal MCP readiness (DSH installer state + .uproject) --------
# Reports whether the project's .uproject enables ModelContextProtocol and
# toolsets, and whether DSH's installer state tracks an Unreal MCP entry.
# Never reads or writes a legacy MCP client config file.
UPROJECT_FILE=$(ls ./*.uproject 2>/dev/null | head -1)
DSH_MCP_STATE="${DSH_HOME:-$HOME/.dsh}/ue-studio-mcp-installer-state.json"
if [ -n "$UPROJECT_FILE" ]; then
  _plugin_on() {
    tr -d '\\r\\n' < "$UPROJECT_FILE" 2>/dev/null \\
      | grep -oE "\\{[^{}]*\\"Name\\"[[:space:]]*:[[:space:]]*\\"$1\\"[^{}]*\\}" \\
      | grep -qE '"Enabled"[[:space:]]*:[[:space:]]*true'
  }
  MCP_SERVER_ON=false; _plugin_on ModelContextProtocol && MCP_SERVER_ON=true
  MCP_TOOLS_ON=false
  for _ts in AllToolsets $(grep -oE '"Name"[[:space:]]*:[[:space:]]*"[A-Za-z]+Tool[Ss]ets?"' "$UPROJECT_FILE" 2>/dev/null \\
                            | sed -E 's/.*"([A-Za-z]+)"$/\\1/'); do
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
      [ "$MCP_SERVER_ON" = true ] || \\
        echo "   - ModelContextProtocol is not enabled in the .uproject — the server never starts"
      [ "$MCP_SERVER_ON" = true ] && [ "$MCP_TOOLS_ON" != true ] && \\
        echo "   - no AllToolsets / toolset plugin enabled — the server starts with (almost) no tools"
      [ -n "$MCP_ENTRY" ] || \\
        echo "   - no unreal-mcp entry recorded in $DSH_MCP_STATE — enable ue-studio-mcp-unreal in DSH or run setup-mcp.sh"
      echo "   Check: bash \\"$DSH_STUDIO_ROOT/tools/mcp/setup-mcp.sh\\" status --project \\"$UPROJECT_FILE\\""
      echo "   Config: bash \\"$DSH_STUDIO_ROOT/tools/mcp/setup-mcp.sh\\" dsh-config --format yaml --project \\"$UPROJECT_FILE\\""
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
    ""|*@latest) echo "   - not pinned to a version: re-run bash \\"$DSH_STUDIO_ROOT/tools/mcp/setup-mcp.sh\\" ue-mcp (init --pin)" ;;
  esac
  [ -d Plugins/UE_MCP_Bridge ] || \\
    echo "   - Plugins/UE_MCP_Bridge is missing — the bridge never loads (run init, then restart the editor)"
  if [ ! -f ue-mcp.yml ]; then
    echo "   - no ue-mcp.yml — copy \\"$DSH_STUDIO_ROOT/docs/templates/ue-mcp.yml\\" to the project root"
  elif ! _uemcp_feedback_off; then
    echo "   - ue-mcp.yml does not disable 'feedback' — feedback(submit) files upstream issues (coordination rule 7)"
  fi
  echo "   Config: bash \\"$DSH_STUDIO_ROOT/tools/mcp/setup-mcp.sh\\" dsh-config --format yaml --channels ue-mcp"
fi"""

VALIDATE_ANIMLOCO_MCP_SH = """\
#!/usr/bin/env bash

# Standalone DSH CLI guard (and stdin-JSON hook twin) for AnimLoco editor and
# build commands. Parses stdin JSON structurally (python3 preferred, jq fallback;
# fails closed on malformed JSON mentioning tool_input or command) and validates
# every flag occurrence case-insensitively with strict token boundaries. Never
# evaluates the command string with the shell.
#
# Usage:
#   bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" --command "<cmd>"
#   printf '{"tool_input":{"command":"<cmd>"}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh"
#
# Snapshot v4 isolated AnimLoco MCP port range: 8011..8029 (never default 8000).
# Exit codes: 0 = allowed, 2 = blocked or usage error.
#
# Guardrail scope: this hook is a best-effort advisory guardrail implemented
# with POSIX awk -- NOT a full Bash 5.2 parser, runtime interpreter, or OS
# sandbox. DSH host permissions and approvals remain the actual security
# boundary. Accepted non-goals include dynamic eval / indirect variable
# expansion, runtime alias expansion, and arbitrary multi-layer encoding
# obfuscation.

block() {
  printf 'AnimLoco MCP guard blocked this command: %s\\n' "$1" >&2
  exit 2
}

is_animloco_port() {
  case "$1" in
    ''|*[!0-9]*) return 1 ;;
    0*) return 1 ;;
  esac
  [ "$1" -ge 8011 ] && [ "$1" -le 8029 ]
}

COMMAND=""
CLI_MODE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --command)
      [ $# -ge 2 ] || block "--command requires a command string"
      COMMAND="$2"
      CLI_MODE=1
      shift 2
      ;;
    --command=*)
      COMMAND="${1#--command=}"
      CLI_MODE=1
      shift
      ;;
    -h|--help)
      sed -n '3,21p' "$0" | sed 's/^# \\{0,1\\}//'
      exit 0
      ;;
    *)
      block "unknown argument: $1"
      ;;
  esac
done

if [ "$CLI_MODE" -eq 0 ]; then
  INPUT=$(cat)
  if command -v python3 >/dev/null 2>&1 || command -v python >/dev/null 2>&1; then
    PYBIN=$(command -v python3 || command -v python)
    COMMAND=$(printf '%s' "$INPUT" | "$PYBIN" -c '
import json, sys
raw = sys.stdin.read()
if not raw.strip():
    sys.exit(0)
try:
    data = json.loads(raw)
except Exception:
    if "tool_input" in raw or "command" in raw:
        sys.stderr.write("malformed JSON payload containing tool_input/command\\n")
        sys.exit(2)
    sys.exit(0)
if not isinstance(data, dict):
    sys.exit(0)
ti = data.get("tool_input")
if isinstance(ti, dict) and isinstance(ti.get("command"), str):
    sys.stdout.write(ti["command"])
')
    PYRC=$?
    [ "$PYRC" -eq 0 ] || block "malformed JSON payload"
  elif command -v jq >/dev/null 2>&1; then
    if ! printf '%s' "$INPUT" | jq -e . >/dev/null 2>&1; then
      case "$INPUT" in
        *tool_input*|*command*) block "malformed JSON payload" ;;
        *) exit 0 ;;
      esac
    fi
    COMMAND=$(printf '%s' "$INPUT" | jq -r 'if (type == "object") and ((.tool_input | type) == "object") and ((.tool_input.command | type) == "string") then .tool_input.command else "" end')
  else
    case "$INPUT" in
      *tool_input*|*command*) block "cannot structurally parse JSON without python3 or jq" ;;
      *) exit 0 ;;
    esac
  fi
fi

[ -n "$COMMAND" ] || exit 0

CMD_LOWER=$(printf '%s' "$COMMAND" | LC_ALL=C tr '[:upper:]' '[:lower:]')

# Module-scoped builds keep the Unreal build mutex and avoid an accidental full
# engine relink. Raw Build.{bat,cmd} / RunUAT.{bat,cmd,exe,sh} BuildPlugin require
# exact -Module=AnimBuildRuntime, -Module=AnimBuildEditor, -WaitMutex, and
# -NoHotReloadFromIDE. Canonical safe_ubt_build.py calls accept --module/--modules
# plus optional --port 8011..8029 (raw -Module= style is still enforced if used).
# Lex COMMAND with a single quote-and-escape-aware POSIX awk pass (never eval).
# - Strips `#...` comments ONLY when unquoted and starting a word, up to \\n.
# - Extracts unquoted and double-quoted `$(...)` (nested, stack-based),
#   unquoted process substitutions `<(...)` / `>(...)`, and backtick `` `...` ``
#   (worklist-based, handling `\\`` escapes) as independent command segments,
#   replacing them in the outer segment with a neutral marker.
# - Handles ANSI-C single quoting `$'...'` (backslash escapes including \\xHH,
#   \\OOO, \\uHHHH, \\UHHHHHHHH, and \\cX, decoded via POSIX awk for heredoc
#   delimiters, coproc names, and --port flags), heredocs `<<` / `<<-` (quoted
#   and unquoted; ignoring `<<<` here-strings) with FIFO per-frame queuing,
#   unquoted `\\`+newline continuations, same-line `DELIM)` closing inside
#   `$(...)`/`<(...)`/`>(...)` (including subshells, empty delimiters, and
#   nested heredocs), and unescaped `$(...)` / backtick extraction in unquoted
#   bodies, and `${...}` parameter expansions (nested, keeping inner `)` from
#   closing an outer `$(...)` while still extracting nested `$(...)` / `<(...)`
#   / `>(...)` / backticks and tracking single-quote pairing inside
#   double-quoted `"${...}"`).
# - Tracks per-frame `case ... in [(]pat) ... ;;|;&|;;& esac` state (including
#   `time -p`/`--`/`-- --` and `coproc [NAME]` prefixes, including quoted/mixed
#   names) so pattern `)` transitions into the arm body instead of prematurely
#   closing `$(...)`, `<(...)`, or `>(...)`.
# - Preserves Windows backslashes inside double quotes and outside quotes except
#   for shell-significant escapes.
# - Splits segments on unquoted, unescaped `&&`, `||`, `;`, `|`, `&`, and \\n
#   (joining non-single-quoted backslash + newline continuations).
CMD_SEGMENTS=$(printf '%s\\n' "$COMMAND" | LC_ALL=C awk '
function init_frame(idx, kind, pdq) {
  f_kind[idx] = kind
  f_p_dq[idx] = pdq
  f_p_sq[idx] = 0
  f_in_sq[idx] = 0
  f_in_dq[idx] = 0
  f_at_word[idx] = 1
  f_at_cmd[idx] = 1
  f_after_time[idx] = 0
  f_after_coproc[idx] = 0
  f_paren[idx] = 0
  f_buf[idx] = ""
  f_word[idx] = ""
  f_deq[idx] = ""
  f_deq_nul[idx] = 0
  f_whas[idx] = 0
  f_wpure[idx] = 1
  f_cd[idx] = 0
  f_hd_qh[idx] = 1
  f_hd_qt[idx] = 0
  f_hd_on[idx] = 0
  f_hd_cur_delim[idx] = ""
  f_hd_cur_tab[idx] = 0
  f_hd_cur_q[idx] = 0
}
function activate_next_hd(idx,    qh) {
  if (f_hd_qh[idx] <= f_hd_qt[idx]) {
    qh = f_hd_qh[idx]
    f_hd_qh[idx] = qh + 1
    f_hd_cur_delim[idx] = f_hd_delim[idx, qh]
    f_hd_cur_tab[idx] = f_hd_tab[idx, qh]
    f_hd_cur_q[idx] = f_hd_q[idx, qh]
    f_hd_on[idx] = 1
  } else {
    f_hd_on[idx] = 0
  }
}
function is_reserved(w) {
  return (w == "if" || w == "then" || w == "elif" || w == "else" || w == "fi" ||
          w == "while" || w == "until" || w == "do" || w == "done" || w == "for" ||
          w == "select" || w == "case" || w == "esac" || w == "in" || w == "function" ||
          w == "time" || w == "coproc" || w == "!" || w == "{" || w == "}")
}
function hex_val(ch,    idx) {
  idx = index("0123456789abcdef", ch)
  if (idx > 0) return idx - 1
  idx = index("0123456789ABCDEF", ch)
  if (idx > 0) return idx - 1
  return -1
}
function decode_ansic_esc(da_s, da_pos,    da_len, da_nxt, da_d1, da_val, da_cnt, da_max, da_ch, da_idx) {
  da_len = length(da_s)
  ansic_nul = 0
  ansic_pos = da_pos + 1
  if (da_pos >= da_len) { ansic_pos = da_pos; return bs }
  da_nxt = substr(da_s, da_pos + 1, 1)
  if (da_nxt == "a") return sprintf("%c", 7)
  if (da_nxt == "b") return sprintf("%c", 8)
  if (da_nxt == "e" || da_nxt == "E") return sprintf("%c", 27)
  if (da_nxt == "f") return sprintf("%c", 12)
  if (da_nxt == "n") return sprintf("%c", 10)
  if (da_nxt == "r") return cr
  if (da_nxt == "t") return ht
  if (da_nxt == "v") return sprintf("%c", 11)
  if (da_nxt == bs) return bs
  if (da_nxt == sq) return sq
  if (da_nxt == dq) return dq
  if (da_nxt == "?") return "?"
  if (da_nxt == "c") {
    if (da_pos + 2 <= da_len) {
      da_ch = substr(da_s, da_pos + 2, 1)
      if (da_ch == sq) return bs da_nxt
      ansic_pos = da_pos + 2
      if (da_ch == bs && da_pos + 3 <= da_len && substr(da_s, da_pos + 3, 1) == bs) {
        ansic_pos = da_pos + 3
      }
      if (da_ch == "?") return sprintf("%c", 127)
      da_idx = index(ansic_ascii, da_ch)
      if (da_idx > 0) {
        da_val = (da_idx + 31) % 32
        if (da_val == 0) { ansic_nul = 1; return "" }
        return sprintf("%c", da_val)
      }
      return da_ch
    }
    return bs da_nxt
  }
  if ((da_nxt == "u" || da_nxt == "U") && da_pos + 2 <= da_len) {
    da_d1 = hex_val(substr(da_s, da_pos + 2, 1))
    if (da_d1 >= 0) {
      da_val = da_d1
      ansic_pos = da_pos + 2
      da_cnt = 1
      da_max = (da_nxt == "u") ? 4 : 8
      while (da_cnt < da_max && ansic_pos + 1 <= da_len) {
        da_ch = substr(da_s, ansic_pos + 1, 1)
        da_d1 = hex_val(da_ch)
        if (da_d1 >= 0) {
          da_val = da_val * 16 + da_d1
          ansic_pos++
          da_cnt++
        } else {
          break
        }
      }
      if (da_val == 0) { ansic_nul = 1; return "" }
      if (da_val <= 127) return sprintf("%c", da_val)
      if (da_val <= 2047) {
        return sprintf("%c%c", 192 + int(da_val / 64), 128 + (da_val % 64))
      }
      if (da_val <= 65535) {
        return sprintf("%c%c%c", 224 + int(da_val / 4096), 128 + (int(da_val / 64) % 64), 128 + (da_val % 64))
      }
      if (da_val <= 1114111) {
        return sprintf("%c%c%c%c", 240 + int(da_val / 262144), 128 + (int(da_val / 4096) % 64), 128 + (int(da_val / 64) % 64), 128 + (da_val % 64))
      }
      return substr(da_s, da_pos, ansic_pos - da_pos + 1)
    }
    return bs da_nxt
  }
  if (da_nxt == "x" && da_pos + 2 <= da_len) {
    da_d1 = hex_val(substr(da_s, da_pos + 2, 1))
    if (da_d1 >= 0) {
      da_val = da_d1
      ansic_pos = da_pos + 2
      if (da_pos + 3 <= da_len) {
        da_d1 = hex_val(substr(da_s, da_pos + 3, 1))
        if (da_d1 >= 0) {
          da_val = da_val * 16 + da_d1
          ansic_pos = da_pos + 3
        }
      }
      if (da_val == 0) { ansic_nul = 1; return "" }
      return sprintf("%c", da_val)
    }
    return bs da_nxt
  }
  if (index("01234567", da_nxt) > 0) {
    da_val = da_nxt + 0
    ansic_pos = da_pos + 1
    da_cnt = 1
    while (da_cnt < 3 && ansic_pos + 1 <= da_len) {
      da_ch = substr(da_s, ansic_pos + 1, 1)
      if (index("01234567", da_ch) > 0) {
        da_val = da_val * 8 + (da_ch + 0)
        ansic_pos++
        da_cnt++
      } else {
        break
      }
    }
    da_val = da_val % 256
    if (da_val == 0) { ansic_nul = 1; return "" }
    return sprintf("%c", da_val)
  }
  return bs da_nxt
}
function finalize_word(    k, st, w, deq, pure, nk) {
  if (!f_whas[d]) return
  w = f_word[d]
  deq = f_deq[d]
  pure = f_wpure[d]
  f_word[d] = ""
  f_deq[d] = ""
  f_deq_nul[d] = 0
  f_whas[d] = 0
  f_wpure[d] = 1
  if (f_cd[d] > 0 && f_paren[d] == f_cbase_paren[d, f_cd[d]]) {
    k = f_cd[d]
    st = f_cst[d, k]
    if (st == 1) {
      if (!f_cgot[d, k]) {
        f_cgot[d, k] = 1
      } else if (pure && w == "in") {
        f_cst[d, k] = 2
        f_cpat_start[d, k] = 1
        f_cpat_paren[d, k] = 0
      }
      return
    }
    if (st == 2) {
      if (pure && w == "esac" && f_cpat_start[d, k]) {
        f_cd[d]--
        f_at_cmd[d] = 0
      } else {
        f_cpat_start[d, k] = 0
      }
      return
    }
    if (st == 3 && f_at_cmd[d] && pure && w == "esac") {
      f_cd[d]--
      f_at_cmd[d] = 0
      f_after_time[d] = 0
      f_after_coproc[d] = 0
      return
    }
  }
  if (f_at_cmd[d]) {
    if (f_after_time[d] > 0) {
      if (pure && f_after_time[d] == 1 && w == "-p") {
        f_after_time[d] = 2
        f_at_cmd[d] = 1
        return
      }
      if (pure && f_after_time[d] <= 2 && w == "--") {
        f_after_time[d] = 3
        f_at_cmd[d] = 1
        return
      }
      if (pure && f_after_time[d] == 3 && w == "--") {
        f_after_time[d] = 0
        f_at_cmd[d] = 1
        return
      }
      f_after_time[d] = 0
    }
    if (f_after_coproc[d]) {
      f_after_coproc[d] = 0
      if (deq ~ /^[A-Za-z_][A-Za-z0-9_]*$/ && (!pure || !is_reserved(w))) {
        f_at_cmd[d] = 1
        return
      }
    }
    if (pure && w == "case") {
      f_cd[d]++
      nk = f_cd[d]
      f_cst[d, nk] = 1
      f_cgot[d, nk] = 0
      f_cpat_start[d, nk] = 0
      f_cpat_paren[d, nk] = 0
      f_cbase_paren[d, nk] = f_paren[d]
      f_at_cmd[d] = 0
    } else if (pure && w == "time") {
      f_at_cmd[d] = 1
      f_after_time[d] = 1
    } else if (pure && w == "coproc") {
      f_at_cmd[d] = 1
      f_after_coproc[d] = 1
    } else if (pure && (w == "if" || w == "then" || w == "elif" || w == "else" || w == "while" || w == "until" || w == "do" || w == "!" || w == "{")) {
      f_at_cmd[d] = 1
    } else {
      f_at_cmd[d] = 0
    }
  } else if (pure && w == "{") {
    f_at_cmd[d] = 1
  }
}
BEGIN {
  sq = sprintf("%c", 39)
  dq = sprintf("%c", 34)
  bs = sprintf("%c", 92)
  bt = sprintf("%c", 96)
  ht = sprintf("%c", 9)
  cr = sprintf("%c", 13)
  ansic_ascii = ""
  for (ai = 32; ai <= 126; ai++) ansic_ascii = ansic_ascii sprintf("%c", ai)
  full = ""
}
{
  if (NR == 1) { full = $0 } else { full = full "\\n" $0 }
}
END {
  if (full == "") exit 0
  qhead = 1
  qtail = 1
  q[1] = full
  while (qhead <= qtail) {
    src = q[qhead]
    qhead++
    if (src == "") continue
    nl = split(src, lines, "\\n")
    d = 0
    init_frame(0, 0, 0)
    in_bt = 0
    bt_in_dq = 0
    bt_buf = ""
    for (li = 1; li <= nl; li++) {
      line = lines[li]
      if (length(line) > 0 && substr(line, length(line), 1) == cr) {
        line = substr(line, 1, length(line) - 1)
      }
      if (!in_bt && (f_hd_on[d] || d > 0)) {
        if (f_hd_on[d]) {
          if (!f_hd_cur_q[d]) {
            while (li < nl) {
              tbs = 0
              ti = length(line)
              while (ti >= 1 && substr(line, ti, 1) == bs) {
                tbs++
                ti--
              }
              if (tbs % 2 == 1) {
                li++
                nline = lines[li]
                if (length(nline) > 0 && substr(nline, length(nline), 1) == cr) {
                  nline = substr(nline, 1, length(nline) - 1)
                }
                line = substr(line, 1, length(line) - 1) nline
              } else {
                break
              }
            }
          }
          hd_cmp = line
          if (f_hd_cur_tab[d]) {
            while (length(hd_cmp) > 0 && substr(hd_cmp, 1, 1) == ht) {
              hd_cmp = substr(hd_cmp, 2)
            }
          }
          if (hd_cmp == f_hd_cur_delim[d]) {
            activate_next_hd(d)
            continue
          }
        }
        hd_matched = 0
        for (hd_k = d; hd_k >= 1; hd_k--) {
          if (f_kind[hd_k] == 1 && f_hd_on[hd_k]) {
            hd_cmp_k = line
            if (f_hd_cur_tab[hd_k]) {
              while (length(hd_cmp_k) > 0 && substr(hd_cmp_k, 1, 1) == ht) {
                hd_cmp_k = substr(hd_cmp_k, 2)
              }
            }
            hd_dlen = length(f_hd_cur_delim[hd_k])
            if (substr(hd_cmp_k, 1, hd_dlen) == f_hd_cur_delim[hd_k] && index(substr(hd_cmp_k, hd_dlen + 1), ")") > 0) {
              while (d > hd_k) {
                if (f_kind[d] != 2 && f_buf[d] != "") print f_buf[d]
                f_buf[d] = ""
                d--
              }
              line = substr(hd_cmp_k, hd_dlen + 1)
              f_hd_on[d] = 0
              f_hd_qh[d] = f_hd_qt[d] + 1
              hd_matched = 1
              break
            }
          }
        }
        if (!hd_matched && f_hd_on[d] && f_hd_cur_q[d]) {
          continue
        }
      }
      n = length(line)
      cont = 0
      bt_cont = 0
      for (i = 1; i <= n; i++) {
        c = substr(line, i, 1)
        if (in_bt) {
          if (c == bs) {
            if (i < n) {
              nxt = substr(line, i + 1, 1)
              if (nxt == bt || nxt == bs || nxt == "$" || (bt_in_dq && nxt == dq)) {
                bt_buf = bt_buf nxt
                i++
              } else {
                bt_buf = bt_buf c
              }
            } else {
              bt_cont = 1
            }
          } else if (c == bt) {
            in_bt = 0
            if (bt_buf != "") {
              q[++qtail] = bt_buf
            }
            bt_buf = ""
          } else {
            bt_buf = bt_buf c
          }
        } else if (f_hd_on[d]) {
          if (c == bs && i < n) {
            nxt = substr(line, i + 1, 1)
            if (nxt == "$" || nxt == bt || nxt == bs) {
              i++
            }
          } else if (c == "$" && i < n && substr(line, i + 1, 1) == "(") {
            i++
            d++
            init_frame(d, 1, 0)
          } else if (c == bt) {
            in_bt = 1
            bt_in_dq = 0
            bt_buf = ""
          }
        } else if (f_in_sq[d]) {
          if (f_in_sq[d] == 2 && c == bs && i < n) {
            if (f_kind[d] != 2) {
              dc = decode_ansic_esc(line, i)
              f_buf[d] = f_buf[d] substr(line, i, ansic_pos - i + 1)
              if (!f_deq_nul[d]) {
                if (ansic_nul) { f_deq_nul[d] = 1 } else { f_deq[d] = f_deq[d] dc }
              }
              i = ansic_pos
            } else {
              i++
            }
          } else {
            if (f_kind[d] != 2) f_buf[d] = f_buf[d] c
            if (c == sq) {
              f_in_sq[d] = 0
            } else if (f_kind[d] != 2 && !f_deq_nul[d]) {
              f_deq[d] = f_deq[d] c
            }
          }
          f_at_word[d] = 0
        } else if (f_in_dq[d]) {
          if (c == bs) {
            if (i < n) {
              nxt = substr(line, i + 1, 1)
              if (nxt == dq || nxt == bs || nxt == bt || nxt == "$") {
                if (f_kind[d] != 2) {
                  f_buf[d] = f_buf[d] c nxt
                  if (!f_deq_nul[d]) f_deq[d] = f_deq[d] nxt
                }
                i++
              } else {
                if (f_kind[d] != 2) {
                  f_buf[d] = f_buf[d] c
                  if (!f_deq_nul[d]) f_deq[d] = f_deq[d] c
                }
              }
            } else {
              cont = 1
            }
          } else if (c == "$" && i < n && substr(line, i + 1, 1) == "(") {
            if (f_kind[d] != 2) {
              f_buf[d] = f_buf[d] "$(SUB)"
              f_at_word[d] = 0
              f_whas[d] = 1
              f_wpure[d] = 0
            }
            i++
            d++
            init_frame(d, 1, 0)
          } else if (c == "$" && i < n && substr(line, i + 1, 1) == "{") {
            if (f_kind[d] != 2) {
              f_buf[d] = f_buf[d] "${PARAM}"
              f_at_word[d] = 0
              f_whas[d] = 1
              f_wpure[d] = 0
            }
            i++
            d++
            init_frame(d, 2, 1)
          } else if (c == bt) {
            if (f_kind[d] != 2) {
              f_buf[d] = f_buf[d] bt "SUB" bt
              f_at_word[d] = 0
            }
            in_bt = 1
            bt_in_dq = 1
            bt_buf = ""
          } else {
            if (f_kind[d] != 2) f_buf[d] = f_buf[d] c
            if (c == dq) {
              f_in_dq[d] = 0
            } else if (f_kind[d] != 2 && !f_deq_nul[d]) {
              f_deq[d] = f_deq[d] c
            }
            f_at_word[d] = 0
          }
        } else if (f_kind[d] == 2) {
          if (c == bs) {
            if (i < n) {
              nxt = substr(line, i + 1, 1)
              if (!(f_p_dq[d] && f_p_sq[d] && nxt == sq)) {
                i++
              }
            } else {
              cont = 1
            }
          } else if (c == "$" && i < n && substr(line, i + 1, 1) == sq && !f_p_sq[d]) {
            f_in_sq[d] = 2
            i++
          } else if (c == sq) {
            if (f_p_dq[d]) {
              f_p_sq[d] = !f_p_sq[d]
            } else {
              f_in_sq[d] = 1
            }
          } else if (c == dq && !f_p_sq[d]) {
            f_in_dq[d] = 1
          } else if (c == "$" && i < n && substr(line, i + 1, 1) == "{") {
            i++
            d++
            init_frame(d, 2, f_p_dq[d - 1])
          } else if ((c == "$" || (!f_p_dq[d] && (c == "<" || c == ">"))) && i < n && substr(line, i + 1, 1) == "(") {
            i++
            d++
            init_frame(d, 1, 0)
          } else if (c == bt) {
            in_bt = 1
            bt_in_dq = f_p_dq[d]
            bt_buf = ""
          } else if (c == "}" && !f_p_sq[d]) {
            d--
          }
        } else {
          if (c == bs) {
            if (i < n) {
              nxt = substr(line, i + 1, 1)
              if (nxt == ";" || nxt == "&" || nxt == "|" || nxt == "#" || nxt == sq || nxt == dq || nxt == bs || nxt == " " || nxt == ht || nxt == "$" || nxt == bt || nxt == "(" || nxt == ")" || nxt == "<" || nxt == ">") {
                f_buf[d] = f_buf[d] c nxt
                if (!f_deq_nul[d]) f_deq[d] = f_deq[d] nxt
                i++
              } else {
                f_buf[d] = f_buf[d] c
              }
              f_at_word[d] = 0
              f_whas[d] = 1
              f_wpure[d] = 0
            } else {
              cont = 1
            }
          } else if (c == "$" && i < n && substr(line, i + 1, 1) == sq) {
            f_in_sq[d] = 2
            f_buf[d] = f_buf[d] c sq
            f_at_word[d] = 0
            f_whas[d] = 1
            f_wpure[d] = 0
            i++
          } else if (c == sq) {
            f_in_sq[d] = 1
            f_buf[d] = f_buf[d] c
            f_at_word[d] = 0
            f_whas[d] = 1
            f_wpure[d] = 0
          } else if (c == dq) {
            f_in_dq[d] = 1
            f_buf[d] = f_buf[d] c
            f_at_word[d] = 0
            f_whas[d] = 1
            f_wpure[d] = 0
          } else if (c == "$" && i < n && substr(line, i + 1, 1) == "{") {
            f_buf[d] = f_buf[d] "${PARAM}"
            f_at_word[d] = 0
            f_whas[d] = 1
            f_wpure[d] = 0
            i++
            d++
            init_frame(d, 2, 0)
          } else if ((c == "$" || c == "<" || c == ">") && i < n && substr(line, i + 1, 1) == "(") {
            f_buf[d] = f_buf[d] c "(SUB)"
            f_at_word[d] = 0
            f_whas[d] = 1
            f_wpure[d] = 0
            i++
            d++
            init_frame(d, 1, 0)
          } else if (c == bt) {
            f_buf[d] = f_buf[d] bt "SUB" bt
            f_at_word[d] = 0
            f_whas[d] = 1
            f_wpure[d] = 0
            in_bt = 1
            bt_in_dq = 0
            bt_buf = ""
          } else if (c == "<" && i < n && substr(line, i + 1, 1) == "<") {
            finalize_word()
            if (i + 2 <= n && substr(line, i + 2, 1) == "<") {
              f_buf[d] = f_buf[d] "<<<"
              f_at_word[d] = 1
              i += 2
            } else {
              j = i + 2
              hd_strip = 0
              if (j <= n && substr(line, j, 1) == "-") {
                hd_strip = 1
                j++
              }
              while (j <= n && (substr(line, j, 1) == " " || substr(line, j, 1) == ht)) {
                j++
              }
              hd_d = ""
              hd_nul = 0
              hd_quoted = 0
              hd_wsq = 0
              hd_wdq = 0
              hd_whas = 0
              while (j <= n) {
                hc = substr(line, j, 1)
                if (hd_wsq == 2) {
                  if (hc == bs && j < n) {
                    dc = decode_ansic_esc(line, j)
                    if (!hd_nul) {
                      if (ansic_nul) { hd_nul = 1 } else { hd_d = hd_d dc }
                    }
                    j = ansic_pos
                  } else if (hc == sq) {
                    hd_wsq = 0
                  } else if (!hd_nul) {
                    hd_d = hd_d hc
                  }
                } else if (hd_wsq == 1) {
                  if (hc == sq) {
                    hd_wsq = 0
                  } else if (!hd_nul) {
                    hd_d = hd_d hc
                  }
                } else if (hd_wdq) {
                  if (hc == bs && j < n) {
                    hn = substr(line, j + 1, 1)
                    if (hn == dq || hn == bs || hn == "$" || hn == bt) {
                      if (!hd_nul) hd_d = hd_d hn
                      j++
                    } else if (!hd_nul) {
                      hd_d = hd_d hc
                    }
                  } else if (hc == dq) {
                    hd_wdq = 0
                  } else if (!hd_nul) {
                    hd_d = hd_d hc
                  }
                } else {
                  if (hc == " " || hc == ht || hc == ";" || hc == "&" || hc == "|" || hc == "<" || hc == ">" || hc == "(" || hc == ")") {
                    break
                  }
                  if (hc == "$" && j < n && substr(line, j + 1, 1) == sq) {
                    hd_quoted = 1
                    hd_wsq = 2
                    hd_whas = 1
                    j++
                  } else if (hc == sq) {
                    hd_quoted = 1
                    hd_wsq = 1
                    hd_whas = 1
                  } else if (hc == dq) {
                    hd_quoted = 1
                    hd_wdq = 1
                    hd_whas = 1
                  } else if (hc == bs) {
                    hd_quoted = 1
                    hd_whas = 1
                    if (j < n) {
                      j++
                      if (!hd_nul) hd_d = hd_d substr(line, j, 1)
                    }
                  } else {
                    if (!hd_nul) hd_d = hd_d hc
                    hd_whas = 1
                  }
                }
                j++
              }
              if (hd_whas) {
                f_hd_qt[d]++
                qt = f_hd_qt[d]
                f_hd_delim[d, qt] = hd_d
                f_hd_tab[d, qt] = hd_strip
                f_hd_q[d, qt] = hd_quoted
              }
              f_buf[d] = f_buf[d] " <<HD"
              f_at_word[d] = 1
              i = j - 1
            }
          } else if (c == "(") {
            finalize_word()
            if (f_cd[d] > 0 && f_cst[d, f_cd[d]] == 2 && f_paren[d] == f_cbase_paren[d, f_cd[d]]) {
              if (f_cpat_start[d, f_cd[d]]) {
                f_cpat_start[d, f_cd[d]] = 0
              } else {
                f_cpat_paren[d, f_cd[d]]++
              }
              f_buf[d] = f_buf[d] c
              f_at_word[d] = 0
            } else if (f_kind[d] == 1 || f_cd[d] > 0) {
              f_paren[d]++
              f_buf[d] = f_buf[d] c
              f_at_word[d] = 1
              f_at_cmd[d] = 1
              f_after_time[d] = 0
              f_after_coproc[d] = 0
            } else {
              f_buf[d] = f_buf[d] c
              f_at_word[d] = 1
              f_at_cmd[d] = 1
              f_after_time[d] = 0
              f_after_coproc[d] = 0
            }
          } else if (c == ")") {
            finalize_word()
            if (f_cd[d] > 0 && f_cst[d, f_cd[d]] == 2 && f_paren[d] == f_cbase_paren[d, f_cd[d]]) {
              if (f_cpat_paren[d, f_cd[d]] > 0) {
                f_cpat_paren[d, f_cd[d]]--
                f_buf[d] = f_buf[d] c
                f_at_word[d] = 0
              } else {
                f_cst[d, f_cd[d]] = 3
                f_buf[d] = ""
                f_at_word[d] = 1
                f_at_cmd[d] = 1
                f_after_time[d] = 0
                f_after_coproc[d] = 0
              }
            } else if ((f_kind[d] == 1 || f_cd[d] > 0) && f_paren[d] > 0) {
              f_paren[d]--
              f_buf[d] = f_buf[d] c
              f_at_word[d] = 0
              f_after_time[d] = 0
              f_after_coproc[d] = 0
              # Preserve f_at_cmd[d] == 1 across empty `()` (e.g., `f() { case ... }` / `f() case ...`).
            } else if (f_kind[d] == 1) {
              if (f_buf[d] != "") print f_buf[d]
              f_buf[d] = ""
              d--
            } else {
              f_buf[d] = f_buf[d] c
              f_at_word[d] = 0
              f_at_cmd[d] = 0
              f_after_time[d] = 0
              f_after_coproc[d] = 0
            }
          } else if (c == "#" && f_at_word[d]) {
            break
          } else if (c == ";") {
            finalize_word()
            if (f_cd[d] > 0 && f_cst[d, f_cd[d]] == 3 && f_paren[d] == f_cbase_paren[d, f_cd[d]] && i < n && (substr(line, i + 1, 1) == ";" || substr(line, i + 1, 1) == "&")) {
              nxt = substr(line, i + 1, 1)
              i++
              if (nxt == ";" && i < n && substr(line, i + 1, 1) == "&") i++
              if (f_buf[d] != "") print f_buf[d]
              f_buf[d] = ""
              f_cst[d, f_cd[d]] = 2
              f_cpat_start[d, f_cd[d]] = 1
              f_cpat_paren[d, f_cd[d]] = 0
              f_at_word[d] = 1
              f_at_cmd[d] = 1
              f_after_time[d] = 0
              f_after_coproc[d] = 0
            } else {
              if (f_buf[d] != "") print f_buf[d]
              f_buf[d] = ""
              f_at_word[d] = 1
              f_after_time[d] = 0
              f_after_coproc[d] = 0
              if (f_cd[d] == 0 || f_cst[d, f_cd[d]] == 3 || f_paren[d] > f_cbase_paren[d, f_cd[d]]) {
                f_at_cmd[d] = 1
              }
            }
          } else if (c == "&") {
            finalize_word()
            if (i < n && substr(line, i + 1, 1) == "&") i++
            if (f_buf[d] != "") print f_buf[d]
            f_buf[d] = ""
            f_at_word[d] = 1
            f_at_cmd[d] = 1
            f_after_time[d] = 0
            f_after_coproc[d] = 0
          } else if (c == "|") {
            finalize_word()
            if (f_cd[d] > 0 && f_cst[d, f_cd[d]] == 2 && f_paren[d] == f_cbase_paren[d, f_cd[d]]) {
              f_buf[d] = f_buf[d] c
              f_at_word[d] = 1
              f_cpat_start[d, f_cd[d]] = 0
            } else {
              if (i < n && substr(line, i + 1, 1) == "|") i++
              if (f_buf[d] != "") print f_buf[d]
              f_buf[d] = ""
              f_at_word[d] = 1
              f_at_cmd[d] = 1
              f_after_time[d] = 0
              f_after_coproc[d] = 0
            }
          } else if (c == " " || c == ht) {
            finalize_word()
            f_buf[d] = f_buf[d] c
            f_at_word[d] = 1
          } else {
            f_buf[d] = f_buf[d] c
            f_word[d] = f_word[d] c
            if (!f_deq_nul[d]) f_deq[d] = f_deq[d] c
            f_whas[d] = 1
            f_at_word[d] = 0
          }
        }
      }
      if (in_bt) {
        if (!bt_cont) {
          bt_buf = bt_buf "\\n"
        }
      } else if (f_hd_on[d]) {
        # Remain in heredoc body mode until the matching delimiter line.
      } else if (f_kind[d] == 2) {
        # Remain inside parameter expansion until the matching closing brace.
      } else if (f_in_sq[d] || (f_in_dq[d] && !cont)) {
        f_buf[d] = f_buf[d] " "
      } else if (!cont) {
        finalize_word()
        if (!(f_cd[d] > 0 && f_cst[d, f_cd[d]] == 2 && f_paren[d] == f_cbase_paren[d, f_cd[d]])) {
          if (f_buf[d] != "") print f_buf[d]
          f_buf[d] = ""
          f_at_cmd[d] = 1
          f_after_time[d] = 0
          f_after_coproc[d] = 0
        }
        f_at_word[d] = 1
        if (f_hd_qh[d] <= f_hd_qt[d]) {
          activate_next_hd(d)
        }
      }
    }
    if (in_bt && bt_buf != "") {
      q[++qtail] = bt_buf
    }
    while (d >= 0) {
      if (f_kind[d] != 2 && f_buf[d] != "") print f_buf[d]
      f_buf[d] = ""
      d--
    }
  }
}')

while IFS= read -r seg; do
  seg_low=$(printf '%s' "$seg" | LC_ALL=C tr '[:upper:]' '[:lower:]')
  [ -n "$seg_low" ] || continue

  if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])build\\.(bat|cmd)([^a-z0-9_.-]|$)|(^|[^a-z0-9_.-])runuat(\\.(bat|cmd|exe|sh))?([[:space:]"'"'"'](.*[[:space:]"'"'"'])?)buildplugin([^a-z0-9_.-]|$)'; then
    printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-module=animbuildruntime([[:space:]"'"'"']|$)' || block "build must include exact -Module=AnimBuildRuntime"
    printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-module=animbuildeditor([[:space:]"'"'"']|$)' || block "build must include exact -Module=AnimBuildEditor"
    printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-waitmutex([[:space:]"'"'"']|$)' || block "build must include exact -WaitMutex"
    printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-nohotreloadfromide([[:space:]"'"'"']|$)' || block "build must include exact -NoHotReloadFromIDE"
  fi

  if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])safe_ubt_build\\.py([^a-z0-9_.-]|$)'; then
    # Always validate every --port / --por (unambiguous argparse prefix) occurrence
    # regardless of whether raw -Module=/-WaitMutex/-NoHotReloadFromIDE flags appear.
    # Full quote-and-escape-aware word tokenization strips partial quotes and escapes
    # across the entire token (while preserving Windows backslashes on non-flag values).
    SB_FIRST_PORT=""
    while IFS= read -r ptok; do
      [ -n "$ptok" ] || continue
      pval="$ptok"
      is_animloco_port "$pval" || block "safe_ubt_build.py --port must be isolated port 8011..8029 (found '$pval')"
      if [ -z "$SB_FIRST_PORT" ]; then
        SB_FIRST_PORT="$pval"
      elif [ "$pval" != "$SB_FIRST_PORT" ]; then
        block "conflicting safe_ubt_build.py --port values ($SB_FIRST_PORT vs $pval)"
      fi
    done < <(printf '%s\\n' "$seg" | LC_ALL=C awk '
      function hex_val(ch,    idx) {
        idx = index("0123456789abcdef", ch)
        if (idx > 0) return idx - 1
        idx = index("0123456789ABCDEF", ch)
        if (idx > 0) return idx - 1
        return -1
      }
      function decode_ansic_esc(da_s, da_pos,    da_len, da_nxt, da_d1, da_val, da_cnt, da_max, da_ch, da_idx) {
        da_len = length(da_s)
        ansic_nul = 0
        ansic_pos = da_pos + 1
        if (da_pos >= da_len) { ansic_pos = da_pos; return bs }
        da_nxt = substr(da_s, da_pos + 1, 1)
        if (da_nxt == "a") return sprintf("%c", 7)
        if (da_nxt == "b") return sprintf("%c", 8)
        if (da_nxt == "e" || da_nxt == "E") return sprintf("%c", 27)
        if (da_nxt == "f") return sprintf("%c", 12)
        if (da_nxt == "n") return sprintf("%c", 10)
        if (da_nxt == "r") return cr
        if (da_nxt == "t") return ht
        if (da_nxt == "v") return sprintf("%c", 11)
        if (da_nxt == bs) return bs
        if (da_nxt == sq) return sq
        if (da_nxt == dq) return dq
        if (da_nxt == "?") return "?"
        if (da_nxt == "c") {
          if (da_pos + 2 <= da_len) {
            da_ch = substr(da_s, da_pos + 2, 1)
            if (da_ch == sq) return bs da_nxt
            ansic_pos = da_pos + 2
            if (da_ch == bs && da_pos + 3 <= da_len && substr(da_s, da_pos + 3, 1) == bs) {
              ansic_pos = da_pos + 3
            }
            if (da_ch == "?") return sprintf("%c", 127)
            da_idx = index(ansic_ascii, da_ch)
            if (da_idx > 0) {
              da_val = (da_idx + 31) % 32
              if (da_val == 0) { ansic_nul = 1; return "" }
              return sprintf("%c", da_val)
            }
            return da_ch
          }
          return bs da_nxt
        }
        if ((da_nxt == "u" || da_nxt == "U") && da_pos + 2 <= da_len) {
          da_d1 = hex_val(substr(da_s, da_pos + 2, 1))
          if (da_d1 >= 0) {
            da_val = da_d1
            ansic_pos = da_pos + 2
            da_cnt = 1
            da_max = (da_nxt == "u") ? 4 : 8
            while (da_cnt < da_max && ansic_pos + 1 <= da_len) {
              da_ch = substr(da_s, ansic_pos + 1, 1)
              da_d1 = hex_val(da_ch)
              if (da_d1 >= 0) {
                da_val = da_val * 16 + da_d1
                ansic_pos++
                da_cnt++
              } else {
                break
              }
            }
            if (da_val == 0) { ansic_nul = 1; return "" }
            if (da_val <= 127) return sprintf("%c", da_val)
            if (da_val <= 2047) {
              return sprintf("%c%c", 192 + int(da_val / 64), 128 + (da_val % 64))
            }
            if (da_val <= 65535) {
              return sprintf("%c%c%c", 224 + int(da_val / 4096), 128 + (int(da_val / 64) % 64), 128 + (da_val % 64))
            }
            if (da_val <= 1114111) {
              return sprintf("%c%c%c%c", 240 + int(da_val / 262144), 128 + (int(da_val / 4096) % 64), 128 + (int(da_val / 64) % 64), 128 + (da_val % 64))
            }
            return substr(da_s, da_pos, ansic_pos - da_pos + 1)
          }
          return bs da_nxt
        }
        if (da_nxt == "x" && da_pos + 2 <= da_len) {
          da_d1 = hex_val(substr(da_s, da_pos + 2, 1))
          if (da_d1 >= 0) {
            da_val = da_d1
            ansic_pos = da_pos + 2
            if (da_pos + 3 <= da_len) {
              da_d1 = hex_val(substr(da_s, da_pos + 3, 1))
              if (da_d1 >= 0) {
                da_val = da_val * 16 + da_d1
                ansic_pos = da_pos + 3
              }
            }
            if (da_val == 0) { ansic_nul = 1; return "" }
            return sprintf("%c", da_val)
          }
          return bs da_nxt
        }
        if (index("01234567", da_nxt) > 0) {
          da_val = da_nxt + 0
          ansic_pos = da_pos + 1
          da_cnt = 1
          while (da_cnt < 3 && ansic_pos + 1 <= da_len) {
            da_ch = substr(da_s, ansic_pos + 1, 1)
            if (index("01234567", da_ch) > 0) {
              da_val = da_val * 8 + (da_ch + 0)
              ansic_pos++
              da_cnt++
            } else {
              break
            }
          }
          da_val = da_val % 256
          if (da_val == 0) { ansic_nul = 1; return "" }
          return sprintf("%c", da_val)
        }
        return bs da_nxt
      }
      BEGIN {
        sq = sprintf("%c", 39)
        dq = sprintf("%c", 34)
        bs = sprintf("%c", 92)
        bt = sprintf("%c", 96)
        ht = sprintf("%c", 9)
        cr = sprintf("%c", 13)
        ansic_ascii = ""
        for (ai = 32; ai <= 126; ai++) ansic_ascii = ansic_ascii sprintf("%c", ai)
      }
      {
        s = $0
        len = length(s)
        in_sq = 0
        in_dq = 0
        in_tok = 0
        tok = ""
        tok_nul = 0
        ntok = 0
        for (i = 1; i <= len; i++) {
          c = substr(s, i, 1)
          if (in_sq) {
            if (in_sq == 2 && c == bs && i < len) {
              dc = decode_ansic_esc(s, i)
              if (!tok_nul) {
                if (ansic_nul) { tok_nul = 1 } else { tok = tok dc }
              }
              i = ansic_pos
            } else if (c == sq) {
              in_sq = 0
            } else if (!tok_nul) {
              tok = tok c
            }
            in_tok = 1
          } else if (in_dq) {
            if (c == bs && i < len) {
              nxt = substr(s, i + 1, 1)
              if (nxt == dq || nxt == bs || nxt == bt || nxt == "$") {
                if (!tok_nul) tok = tok nxt
                i++
              } else if (!tok_nul) {
                tok = tok c
              }
            } else if (c == dq) {
              in_dq = 0
            } else if (!tok_nul) {
              tok = tok c
            }
            in_tok = 1
          } else {
            if (c == " " || c == ht) {
              if (in_tok) {
                toks[++ntok] = tok
                tok = ""
                tok_nul = 0
                in_tok = 0
              }
            } else if (c == "$" && i < len && substr(s, i + 1, 1) == sq) {
              in_sq = 2
              in_tok = 1
              i++
            } else if (c == sq) {
              in_sq = 1
              in_tok = 1
            } else if (c == dq) {
              in_dq = 1
              in_tok = 1
            } else if (c == bs && i < len) {
              nxt = substr(s, i + 1, 1)
              if (substr(tok, 1, 1) == "-" || nxt == "-" || nxt == sq || nxt == dq || nxt == bs || nxt == "=" || nxt == " " || nxt == ht || nxt == ";" || nxt == "&" || nxt == "|" || nxt == "#" || nxt == "$" || nxt == bt || nxt == "(" || nxt == ")") {
                if (!tok_nul) tok = tok nxt
                i++
              } else if (!tok_nul) {
                tok = tok c
              }
              in_tok = 1
            } else {
              if (!tok_nul) tok = tok c
              in_tok = 1
            }
          }
        }
        if (in_tok) {
          toks[++ntok] = tok
        }
        for (i = 1; i <= ntok; i++) {
          tok = toks[i]
          if (tolower(tok) ~ /^--por(t)?$/) {
            if (i + 1 <= ntok) {
              v = toks[i + 1]
              if (v == "" || substr(v, 1, 1) == "-") {
                print "<MISSING>"
              } else {
                print v
                i++
              }
            } else {
              print "<MISSING>"
            }
          } else if (tolower(tok) ~ /^--por(t)?=/) {
            eq = index(tok, "=")
            v = substr(tok, eq + 1)
            if (v == "") { print "<MISSING>" } else { print v }
          }
        }
      }')
    if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])(-module=|(-waitmutex|-nohotreloadfromide)([[:space:]"'"'"'=]|$))'; then
      printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-module=animbuildruntime([[:space:]"'"'"']|$)' || block "build must include exact -Module=AnimBuildRuntime"
      printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-module=animbuildeditor([[:space:]"'"'"']|$)' || block "build must include exact -Module=AnimBuildEditor"
      printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-waitmutex([[:space:]"'"'"']|$)' || block "build must include exact -WaitMutex"
      printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-nohotreloadfromide([[:space:]"'"'"']|$)' || block "build must include exact -NoHotReloadFromIDE"
    else
      SB_MODS=$(printf '%s\\n' "$seg_low" | LC_ALL=C awk '
        BEGIN { sq = sprintf("%c", 39); dq = sprintf("%c", 34) }
        function unquote(s,    q) {
          while (length(s) >= 2) {
            q = substr(s, 1, 1)
            if ((q == dq || q == sq) && substr(s, length(s), 1) == q) {
              s = substr(s, 2, length(s) - 2)
            } else {
              break
            }
          }
          return s
        }
        {
          for (i = 1; i <= NF; i++) {
            tok = unquote($i)
            if (tok == "--module") {
              if (i + 1 <= NF) { print unquote($(i + 1)); i++ }
            } else if (substr(tok, 1, 9) == "--module=") {
              print unquote(substr(tok, 10))
            } else if (tok == "--modules") {
              while (i + 1 <= NF) {
                nxt = unquote($(i + 1))
                if (substr(nxt, 1, 1) == "-") break
                i++
                print nxt
              }
            } else if (substr(tok, 1, 10) == "--modules=") {
              print unquote(substr(tok, 11))
            }
          }
        }')
      printf '%s\\n' "$SB_MODS" | LC_ALL=C grep -qx 'animbuildruntime' || block "safe_ubt_build.py must include exact --module AnimBuildRuntime"
      printf '%s\\n' "$SB_MODS" | LC_ALL=C grep -qx 'animbuildeditor' || block "safe_ubt_build.py must include exact --module AnimBuildEditor"
    fi
  fi
done <<< "$CMD_SEGMENTS"

# Validate EVERY occurrence of ModelContextProtocolPort= (case-insensitive).
# Reject empty, negative, leading-zero, trailing-alpha, out-of-range, or conflicting values.
FIRST_PORT=""
if printf '%s' "$CMD_LOWER" | LC_ALL=C grep -qF 'modelcontextprotocolport='; then
  COUNT=0
  while IFS= read -r tok; do
    [ -n "$tok" ] || continue
    COUNT=$((COUNT + 1))
    val="${tok#*=}"
    case "$val" in '"'* ) val="${val#\\"}" ;; "'"* ) val="${val#\\'}" ;; esac
    case "$val" in *'"' ) val="${val%\\"}" ;; *"'" ) val="${val%\\'}" ;; esac
    is_animloco_port "$val" || block "MCP editor commands must use isolated port 8011..8029 (found '$val')"
    if [ -z "$FIRST_PORT" ]; then
      FIRST_PORT="$val"
    elif [ "$val" != "$FIRST_PORT" ]; then
      block "conflicting ModelContextProtocolPort values ($FIRST_PORT vs $val)"
    fi
  done < <(printf '%s\\n' "$CMD_LOWER" | LC_ALL=C grep -oE 'modelcontextprotocolport=[^[:space:];|&<>()]*')
  [ "$COUNT" -gt 0 ] || block "invalid ModelContextProtocolPort flag"
fi

# Only an editor started on an isolated AnimLoco port (8011..8029) may be
# stopped. Check each command segment independently so chained commands like
# `Stop-Process -Name UnrealEditor -Force; echo -ModelContextProtocolPort=8017`
# or `taskkill /F /FI "IMAGENAME eq UnrealEditor.exe" && echo -ModelContextProtocolPort=8017`
# cannot launder a broad UnrealEditor kill.
while IFS= read -r seg; do
  seg_low=$(printf '%s' "$seg" | LC_ALL=C tr '[:upper:]' '[:lower:]')
  [ -n "$seg_low" ] || continue
  if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])(taskkill(\\.exe)?|stop-process)([^a-z0-9_.-]|$)' && printf '%s' "$seg_low" | LC_ALL=C grep -qF 'unrealeditor'; then
    if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])taskkill(\\.exe)?([^a-z0-9_.-]|$).*([/-]im([[:space:]]+|[=:]|["'"'"'])["'"'"']*unrealeditor)'; then
      block "taskkill /IM UnrealEditor is forbidden; stop only by exact PID/command line for port 8011..8029"
    fi
    if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])taskkill(\\.exe)?([^a-z0-9_.-]|$).*([/-]fi([[:space:]]+|[=:]|["'"'"']))'; then
      block "taskkill /FI targeting UnrealEditor is forbidden; stop only by exact PID/command line for port 8011..8029"
    fi
    STOP_PORT=""
    if printf '%s' "$seg_low" | LC_ALL=C grep -qF 'modelcontextprotocolport='; then
      while IFS= read -r tok; do
        [ -n "$tok" ] || continue
        val="${tok#*=}"
        case "$val" in '"'* ) val="${val#\\"}" ;; "'"* ) val="${val#\\'}" ;; esac
        case "$val" in *'"' ) val="${val%\\"}" ;; *"'" ) val="${val%\\'}" ;; esac
        is_animloco_port "$val" || block "stop UnrealEditor by an exact -ModelContextProtocolPort=<8011..8029> command line"
        STOP_PORT="$val"
      done < <(printf '%s\\n' "$seg_low" | LC_ALL=C grep -oE 'modelcontextprotocolport=[^[:space:];|&<>()]*')
    fi
    is_animloco_port "$STOP_PORT" || block "stop UnrealEditor by an exact -ModelContextProtocolPort=<8011..8029> command line"
  fi
done <<< "$CMD_SEGMENTS"

exit 0
"""

# Note: keep single-line regex replacements carefully ordered so we never corrupt
# bash quotes or regex escapes.


def _write_exec(path: Path, content: str, source: Path | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    mode = source.stat().st_mode if source and source.is_file() else 0o755
    if path.suffix.lower() in {".sh", ".bash"}:
        mode |= stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    os.chmod(path, mode)


def _quote_dsh_root_outside_quotes(text: str) -> str:
    """Ensure executable shell text never leaves $DSH_UE_STUDIO_ROOT unquoted.

    Comment lines are left clean except standardizing quoted examples.
    Inside code lines, occurrences not already inside double quotes are wrapped
    as "$DSH_UE_STUDIO_ROOT" (along with any immediately contiguous path suffix).
    """
    out_lines: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            # Quote bare $DSH_UE_STUDIO_ROOT inside comments only when it isn't
            # already wrapped in quotes, keeping readability clean.
            line = re.sub(
                r'(?<!")(?<!\{)\$DSH_UE_STUDIO_ROOT(?:/[A-Za-z0-9_.*-]+)*',
                lambda m: '"' + m.group(0) + '"',
                line,
            )
            out_lines.append(line)
            continue
        out_lines.append(_quote_dsh_root_in_code_line(line))
    return "\n".join(out_lines) + "\n"


def _quote_dsh_root_in_code_line(line: str) -> str:
    if "$DSH_UE_STUDIO_ROOT" not in line and "${DSH_UE_STUDIO_ROOT" not in line:
        return line
    # Walk character-by-character tracking single/double quote state so we never
    # double-quote an already-quoted expansion.
    res: list[str] = []
    i = 0
    n = len(line)
    in_single = False
    in_double = False
    while i < n:
        ch = line[i]
        if ch == "\\" and not in_single and i + 1 < n:
            res.append(line[i : i + 2])
            i += 2
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            res.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            res.append(ch)
            i += 1
            continue
        if not in_double and line.startswith("$DSH_UE_STUDIO_ROOT", i):
            end = i + len("$DSH_UE_STUDIO_ROOT")
            # Avoid matching $DSH_UE_STUDIO_ROOT_FOO
            if end < n and (line[end].isalnum() or line[end] == "_"):
                res.append(line[i:end])
                i = end
                continue
            # Single-quoted strings leave $ literal, so quote only outside single quotes.
            if not in_single:
                j = end
                while j < n and line[j] not in " \t\n;|&><)`'\"" :
                    j += 1
                res.append('"' + line[i:j] + '"')
                i = j
                continue
        res.append(ch)
        i += 1
    return "".join(res)


def _replace_hook_preamble(text: str, name: str) -> str:
    # Standard 17-hook preamble block (# --- work from the project root --- ... CCGS_ROOT cd)
    std_pat = re.compile(
        r"# --- work from the project root -+.*?\[ -n \"\$CCGS_ROOT\" \] && cd \"\$CCGS_ROOT\" 2>/dev/null \|\| true",
        re.S,
    )
    if std_pat.search(text):
        return std_pat.sub(lambda _: DSH_HOOK_PREAMBLE, text, count=1)

    # Short validate-read.sh preamble
    short_pat = re.compile(
        r"# [^\n]*project root[^\n]*\n#[^\n]*CLAUDE_PROJECT_DIR[^\n]*\nif \[ -f \"project\.yaml\" \].*?\[ -n \"\$CCGS_ROOT\" \] && cd \"\$CCGS_ROOT\" 2>/dev/null \|\| true",
        re.S,
    )
    if short_pat.search(text):
        return short_pat.sub(lambda _: DSH_HOOK_PREAMBLE, text, count=1)

    # Safety fallback if upstream tweaks comment wording
    if 'CCGS_ROOT="$PWD"' in text and 'dirname "${BASH_SOURCE[0]}")/../..' in text:
        raise ValueError(f"Unrecognized hook preamble in {name}; refusing partial conversion")
    return text


def _clean_common_claude_prose(text: str) -> str:
    # Replace specific multi-word phrases first to prevent awkward wording or blind corruption.
    replacements = [
        ("Claude Code Game Studios — Session Context", "DSH UE Studio — Session Context"),
        ("Claude Code Game Studios", "DSH UE Studio"),
        ("upstream Claude Code Game Studios", "DSH UE Studio"),
        ("Claude Code's own internal agents", "DSH internal helper agents"),
        ("Claude Code's internal agents", "DSH internal helper agents"),
        ("per Claude Code hooks reference", "DSH standalone guardrail payload format"),
        ("Claude Code SubagentStart hook", "DSH standalone SubagentStart guardrail"),
        ("Claude Code SubagentStop hook", "DSH standalone SubagentStop guardrail"),
        ("Claude Code InstructionsLoaded hook", "DSH standalone InstructionsLoaded guardrail"),
        ("Claude Code PreCompact hook", "DSH standalone PreCompact guardrail"),
        ("Claude Code PreToolUse hook", "DSH standalone PreToolUse guardrail"),
        ("Claude Code PostToolUse hook", "DSH standalone PostToolUse guardrail"),
        ("Claude Code Stop hook", "DSH standalone Stop guardrail"),
        ("Claude Code needs your attention", "DSH UE Studio needs your attention"),
        ("'Claude Code'", "'DSH UE Studio'"),
        ("Claude Code writes PreCompact stdout", "PreCompact callers route stdout"),
        ("Claude Code enforces no timeout", "this standalone runner enforces no built-in timeout"),
        ("Claude Code does not enforce its timeout", "this standalone runner does not enforce a built-in timeout"),
        ("Claude Code shows that text to neither the user nor Claude", "stdout JSON carries advisory messages to both the user and the agent"),
        ("Claude Code sends a file tool's path", "Callers pass a file tool's path"),
        ("Claude Code sends\n# it ABSOLUTE", "Callers may send\n# it ABSOLUTE"),
        ("Claude Code sends it ABSOLUTE", "Callers may send it ABSOLUTE"),
        ("Claude Code sends a notification", "DSH UE Studio sends a notification"),
        ("Claude Code permission-checks every injected command", "Upstream hosts permission-check injected commands"),
        ("under `claude -p`", "in non-interactive runs"),
        ("Claude Code", "DeepSeek Harness"),
        ("CLAUDE_PROJECT_DIR", "DSH_PROJECT_DIR"),
        ("CLAUDE_SKILL_DIR", "DSH_UE_STUDIO_ROOT"),
        ("CLAUDE_CONFIG_DIR", "DSH_HOME"),
        ("CLAUDE_PLUGIN_ROOT", "DSH_UE_STUDIO_ROOT"),
        ("neither the user nor Claude", "neither the user nor the agent"),
        ("the user and Claude", "the user and the agent"),
        ("the user or Claude", "the user or the agent"),
        ("to Claude next to the tool result", "to the agent next to the tool result"),
        ("fed back to CLAUDE as actionable feedback", "fed back to the agent as actionable feedback"),
        ("so Claude hears about it", "so the agent hears about it"),
        ("Claude never sees it", "the agent never sees it"),
        ("stderr shown to Claude", "stderr shown to the agent"),
        ("when Claude finishes", "when a turn finishes"),
        ("when Claude READS a file", "when the agent reads a file"),
        ("that Claude sees when a session begins", "shown when a session begins"),
        ("Source/CLAUDE.md", "Source/AGENTS.md"),
        ("CLAUDE.local.md", "AGENTS.local.md"),
        ("CLAUDE.md", "AGENTS.md"),
        ("statusline.sh", "project status helper"),
        ("status line", "project status"),
        ("AskUserQuestion", "ask_user_question"),
        ("WebFetch", "web_fetch"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    # Catch any remaining standalone "Claude" word referring to the runtime agent.
    text = re.sub(r"\bClaude\b", "the agent", text)
    return text


def _rewrite_hook_studio_paths(text: str) -> str:
    # Keep project-local legacy fallback pointing to project root docs/ (not plugin root template).
    text = text.replace("$_YH_ROOT/.claude/docs/technical-preferences.md", "$_YH_ROOT/docs/technical-preferences.md")
    text = text.replace(".claude/docs/technical-preferences.md", "docs/technical-preferences.md")

    # Inside code and comments, rewrite .claude/{hooks,scripts,docs,rules,skills,agents}/...
    # to "$DSH_STUDIO_ROOT"/... (or "$DSH_UE_STUDIO_ROOT"/... inside yaml-helper.sh).
    def repl_quoted(m: re.Match[str]) -> str:
        prefix = m.group(1)
        rel = m.group(2)
        if prefix == '"':
            return f'"$DSH_STUDIO_ROOT/{rel}'
        return f'"$DSH_STUDIO_ROOT/{rel}"'

    # Handle already double-quoted ".claude/scripts/$_vr_s"
    text = re.sub(
        r'"\.claude/((?:hooks|scripts|docs|rules|skills|agents|tools)/[^"\n]*)',
        r'"$DSH_STUDIO_ROOT/\1',
        text,
    )
    # Handle backtick-quoted or prose `.claude/...` and bare `.claude/...`
    text = re.sub(
        r'(?<![A-Za-z0-9_/-])\.claude/((?:hooks|scripts|docs|rules|skills|agents|tools)/[A-Za-z0-9_./$*-]+)',
        r'"$DSH_STUDIO_ROOT/\1"',
        text,
    )
    # Clean any accidental double-quoting around existing "$DSH_STUDIO_ROOT/..." inside backticks/parens is fine,
    # and clean `bash "$DSH_STUDIO_ROOT/..."` (already single pair of quotes).
    text = text.replace('""$DSH_STUDIO_ROOT/', '"$DSH_STUDIO_ROOT/')
    text = text.replace('"$DSH_STUDIO_ROOT/hooks/yaml-helper.sh""', '"$DSH_STUDIO_ROOT/hooks/yaml-helper.sh"')
    # Any remaining bare .claude references in hook comments
    text = text.replace(".claude/CLAUDE.md", "AGENTS.md")
    text = re.sub(r"\.claude/settings(?:\.local)?\.json", "DSH permission settings", text)
    text = re.sub(r"\bsettings\.local\.json\b", "DSH local settings", text)
    text = re.sub(r"(?<!\.vscode/)\bsettings\.json\b", "DSH settings", text)
    text = text.replace("~/.claude/skills/", "the user's global skills directory ")
    text = text.replace(".claude/", "<STUDIO>/")
    return text


def _convert_detect_gaps(raw: str) -> str:
    text = _replace_hook_preamble(raw, "detect-gaps.sh")
    # Remove Check 0c, Check 0d, and replace Checks 0e + 0f wholesale.
    pat_0c_to_0f = re.compile(
        r"# --- Check 0c:.*?(?=\nif \[ \"\$FRESH_PROJECT\" = true \]; then)",
        re.S,
    )
    if not pat_0c_to_0f.search(text):
        raise ValueError("detect-gaps.sh structure changed: Checks 0c..0f block not found")
    text = pat_0c_to_0f.sub(lambda _: DSH_DETECT_GAPS_CHECKS_0E_0F + "\n", text, count=1)

    # Update AnimLoco presence check to check studio assets under "$DSH_STUDIO_ROOT"
    text = text.replace(
        '[ -f ".claude/skills/anim-architect/SKILL.md" ] || echo "⚠️  GAP: AnimLoco plugin exists but .claude/skills/anim-architect/SKILL.md is missing"',
        '[ -f "$DSH_STUDIO_ROOT/skills/anim-architect/SKILL.md" ] || echo "⚠️  GAP: AnimLoco plugin exists but skills/anim-architect/SKILL.md is missing"',
    )
    text = text.replace(
        '[ -f ".claude/agents/anim-blueprint-architect.md" ] || echo "⚠️  GAP: AnimLoco plugin exists but anim-blueprint-architect agent is missing"',
        '[ -f "$DSH_STUDIO_ROOT/agents/anim-blueprint-architect.md" ] || echo "⚠️  GAP: AnimLoco plugin exists but anim-blueprint-architect agent is missing"',
    )
    text = text.replace(
        '[ -f ".claude/hooks/validate-animloco-mcp.sh" ] || echo "⚠️  GAP: AnimLoco plugin exists but its MCP safety hook is missing"',
        '[ -f "$DSH_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" ] || echo "⚠️  GAP: AnimLoco plugin exists but its MCP safety hook is missing"',
    )
    text = text.replace(
        'if [ -f ".claude/skills/anim-architect/SKILL.md" ] && ! grep -q \'## Agent handoff\' ".claude/skills/anim-architect/SKILL.md"; then',
        'if [ -f "$DSH_STUDIO_ROOT/skills/anim-architect/SKILL.md" ] && ! grep -q \'## Agent handoff\' "$DSH_STUDIO_ROOT/skills/anim-architect/SKILL.md"; then',
    )
    text = _rewrite_hook_studio_paths(text)
    text = _clean_common_claude_prose(text)
    # Remove any accidental duplicate quotes inside echo strings where we inserted \"$DSH_STUDIO_ROOT/...\"
    text = re.sub(r'echo "([^"]*)"(\$DSH_STUDIO_ROOT/[^"\n]+)"([^"]*)"', r'echo "\1\2\3"', text)
    text = _quote_dsh_root_outside_quotes(text)
    return text


def _convert_update_check(raw: str) -> str:
    text = raw
    text = text.replace('UPDATE_CHECK_VERSION="1.2.0"', 'UPDATE_CHECK_VERSION="2.0.0"')
    text = text.replace('UPDATE_CHECK_EDITION="1.2.0+ue.6"', 'UPDATE_CHECK_EDITION="2.0.0+dsh"')
    text = text.replace(
        'UPDATE_CHECK_REPO="Donchitos/Claude-Code-Game-Studios"',
        'UPDATE_CHECK_REPO="AdaSeraph/DS-UE-Workflow-plugin"',
    )
    text = text.replace(
        "${XDG_CACHE_HOME:-$HOME/.cache}/claude-code-game-studios/latest-release",
        "${XDG_CACHE_HOME:-$HOME/.cache}/dsh-ue-studio/latest-release",
    )
    # Make background network refresh opt-in (only when DSH_UPDATE_CHECK=1 or explicit --check/refresh).
    text = text.replace(
        '  if { [ $((now - checked)) -ge 86400 ] || [ "$checked" -gt "$now" ]; } && [ -f "$_UPDATE_CHECK_SELF" ]; then',
        '  if [ "${DSH_UPDATE_CHECK:-0}" = "1" ] && { [ $((now - checked)) -ge 86400 ] || [ "$checked" -gt "$now" ]; } && [ -f "$_UPDATE_CHECK_SELF" ]; then',
    )
    text = text.replace(
        '    echo "Update: upstream Claude Code Game Studios $latest is out (this Unreal-only edition, $UPDATE_CHECK_EDITION, is built on $UPDATE_CHECK_VERSION). The edition merges upstream releases into itself: upgrade from the edition (UPGRADING.md), not from upstream directly. Upstream notes: https://github.com/$UPDATE_CHECK_REPO/releases/latest — to stop this notice: /settings --local updates.check=false"',
        '    echo "Update: DSH UE Studio $latest is out (installed: $UPDATE_CHECK_VERSION). Release notes: https://github.com/$UPDATE_CHECK_REPO/releases/latest — to disable checks: set updates.check: false in project.local.yaml"',
    )
    # Rewrite direct-execution block cleanly (never fall back to plugin root!).
    pat_main = re.compile(r'if \[ "\$\{BASH_SOURCE\[0\]\}" = "\$0" \]; then.*', re.S)
    new_main = """if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  # Run directly, work from the caller's project root (never the plugin dir).
  _UC_ARG_ROOT=""
  _UC_ARGS=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --project-root)
        if [ $# -ge 2 ]; then _UC_ARG_ROOT="$2"; shift 2; else shift; fi ;;
      --project-root=*)
        _UC_ARG_ROOT="${1#--project-root=}"; shift ;;
      *) _UC_ARGS+=("$1"); shift ;;
    esac
  done
  if [ ${#_UC_ARGS[@]} -gt 0 ]; then set -- "${_UC_ARGS[@]}"; else set --; fi
  if [ -n "$_UC_ARG_ROOT" ] && [ -d "$_UC_ARG_ROOT" ]; then
    PROJECT_ROOT="$(cd "$_UC_ARG_ROOT" 2>/dev/null && pwd)"
  elif [ -n "${DSH_PROJECT_DIR:-}" ] && [ -d "$DSH_PROJECT_DIR" ]; then
    PROJECT_ROOT="$(cd "$DSH_PROJECT_DIR" 2>/dev/null && pwd)"
  else
    PROJECT_ROOT="$PWD"
  fi
  [ -n "$PROJECT_ROOT" ] && cd "$PROJECT_ROOT" 2>/dev/null || true
  case "${1:-}" in
    --check|refresh) update_check_refresh ;;
    notice)  update_check_notice ;;
    *) echo "update-check.sh: usage: bash update-check.sh [--project-root DIR] --check|refresh|notice" ;;
  esac
  exit 0
fi
"""
    if not pat_main.search(text):
        raise ValueError("update-check.sh main guard not found")
    text = pat_main.sub(lambda _: new_main, text, count=1)
    text = text.replace("with the rest of .claude/hooks/", "with the rest of hooks/")
    text = text.replace("`bash update-check.sh refresh` or `notice`", "`bash update-check.sh --check|refresh|notice`")
    text = _clean_common_claude_prose(text)
    text = _quote_dsh_root_outside_quotes(text)
    return text


def _convert_yaml_helper(raw: str) -> str:
    text = raw
    # Replace skill-bootstrap comment using CLAUDE_SKILL_DIR.
    text = text.replace(
        '#   bash "${CLAUDE_SKILL_DIR}/../../hooks/yaml-helper.sh" resolve_config --keys a,b',
        '#   bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" resolve_config --keys a,b',
    )
    text = text.replace(
        "# `${CLAUDE_SKILL_DIR}` is substituted as text before the check, so one plain",
        "# `$DSH_UE_STUDIO_ROOT` points to the studio tree, so one plain",
    )
    text = text.replace("in their `` !`cmd` `` bootstrap line.", "in their DSH preflight block.")
    text = text.replace(".claude/hooks/yaml-helper.sh", '"$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh"')
    text = text.replace("$_YH_ROOT/.claude/docs/technical-preferences.md", "$_YH_ROOT/docs/technical-preferences.md")
    text = text.replace(".claude/docs/technical-preferences.md", "docs/technical-preferences.md")
    text = text.replace(".claude/docs/", '"$DSH_UE_STUDIO_ROOT/docs/')
    text = text.replace(".claude/rules/", '"$DSH_UE_STUDIO_ROOT/rules/')
    # Fix missing trailing quote only in our comment substitutions above where relevant.
    text = re.sub(
        r'"\$DSH_UE_STUDIO_ROOT/(docs|rules)/([A-Za-z0-9_./-]+)(?!")',
        r'"$DSH_UE_STUDIO_ROOT/\1/\2"',
        text,
    )

    # Replace CLI entry point so it NEVER falls back to plugin root (dirname "$0"/../..)!
    pat_cli = re.compile(r'if \[ "\$\{BASH_SOURCE\[0\]\}" = "\$0" \]; then.*', re.S)
    new_cli = """if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  _yh_arg_root=""
  _yh_args=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --project-root)
        if [ $# -ge 2 ]; then
          _yh_arg_root="$2"; shift 2
        else
          echo "yaml-helper.sh: --project-root requires a directory argument" >&2
          echo "yaml-helper.sh: usage: bash yaml-helper.sh [--project-root DIR] resolve_config [--keys k1,k2,...] [<system>]" >&2
          exit 0
        fi ;;
      --project-root=*)
        _yh_arg_root="${1#--project-root=}"; shift ;;
      *) _yh_args+=("$1"); shift ;;
    esac
  done
  if [ ${#_yh_args[@]} -gt 0 ]; then set -- "${_yh_args[@]}"; else set --; fi
  if [ -n "$_yh_arg_root" ]; then
    if [ ! -d "$_yh_arg_root" ]; then
      echo "yaml-helper.sh: --project-root directory not found: $_yh_arg_root" >&2
      exit 2
    fi
    _yh_explicit_root="$(cd "$_yh_arg_root" 2>/dev/null && pwd)"
    DSH_PROJECT_DIR="$_yh_explicit_root"
    export DSH_PROJECT_DIR
  elif [ -n "${DSH_PROJECT_DIR:-}" ] && [ -d "$DSH_PROJECT_DIR" ]; then
    _yh_explicit_root="$(cd "$DSH_PROJECT_DIR" 2>/dev/null && pwd)"
  else
    _yh_explicit_root=""
  fi
  case "${1:-}" in
    resolve_config)
      shift
      # Honor explicit --project-root (or DSH_PROJECT_DIR) even when cwd holds project.yaml.
      if [ -n "$_yh_explicit_root" ]; then
        cd "$_yh_explicit_root" || { echo "yaml-helper.sh: cannot enter project root $_yh_explicit_root" >&2; exit 2; }
      fi
      resolve_config "$@"
      ;;
    resolve_setting|get_yaml_key|get_effective_yaml_key|validate_yaml_enum|validate_enum_value|is_locally_overridable)
      _yh_fn="$1"; shift
      if [ -n "$_yh_explicit_root" ]; then
        _yh_target_root="$_yh_explicit_root"
      else
        _yh_target_root="$PWD"
      fi
      if ! cd "$_yh_target_root"; then
        echo "yaml-helper.sh: cannot enter project root $_yh_target_root" >&2
        exit 2
      fi
      "$_yh_fn" "$@"
      _yh_rc=$?
      [ "$_yh_fn" = is_locally_overridable ] && echo "$_yh_rc"
      exit "$_yh_rc"
      ;;
    *)
      echo "yaml-helper.sh: usage: bash yaml-helper.sh [--project-root DIR] resolve_config [--keys k1,k2,...] [<system>]"
      echo "                       bash yaml-helper.sh [--project-root DIR] resolve_setting|get_yaml_key|get_effective_yaml_key|validate_yaml_enum|validate_enum_value|is_locally_overridable <args>"
      ;;
  esac
  exit 0
fi
"""
    if not pat_cli.search(text):
        raise ValueError("yaml-helper.sh CLI entrypoint not found")
    text = pat_cli.sub(lambda _: new_cli, text, count=1)

    # Rewrite root comment explaining plugin vs project root.
    text = text.replace(
        "# ROOT. Run from a subdirectory, the skill shell's cwd has no project.yaml and\n"
        "# $CLAUDE_PROJECT_DIR is the launch directory, not the repo root, so\n"
        "# rules 1-3 of _yaml_helper_set_root all miss. This file's own location is the\n"
        "# one anchor that cannot drift: hooks/ sits two levels below the root. It only\n"
        "# fills CLAUDE_PROJECT_DIR when that has no project.yaml, so rules 1-2 (cwd\n"
        "# first, for nested projects) keep their precedence.",
        "# ROOT. Run in DSH, this script lives inside the plugin bundle, so its own\n"
        "# directory is NEVER the user's project root. Pass --project-root <dir>, set\n"
        "# DSH_PROJECT_DIR, or invoke from a project root holding project.yaml.",
    )
    text = _clean_common_claude_prose(text)
    text = text.replace("resolved-config block", "resolved project config")
    text = text.replace("allowed-tools", "metadata.allowed-tools")
    text = text.replace('`"$DSH_UE_STUDIO_ROOT/docs/', '"$DSH_UE_STUDIO_ROOT/docs/')
    text = text.replace('.md"`', '.md"')
    text = _quote_dsh_root_outside_quotes(text)
    return text


def _convert_validate_skill_change(raw: str) -> str:
    text = _replace_hook_preamble(raw, "validate-skill-change.sh")
    # Fix literal regex bug and remove ~/.claude/skills/ comments.
    text = text.replace(
        "# Fires when any file inside .claude/skills/ is written or edited.",
        "# Fires when any file inside a project's skills/ directory is written or edited.",
    )
    text = text.replace(
        "# `.claude//skills//help//SKILL.md`, which no path test below matches. The hook",
        "# `skills//help//SKILL.md`, which no path test below matches. The hook",
    )
    text = text.replace(
        "# Make the path project-relative, as validate-assets.sh does. Claude Code sends\n"
        "# it ABSOLUTE, and a match on `/.claude/skills/` anywhere in it also fired on\n"
        "# the user's own skills in ~/.claude/skills/, naming a skill this project does\n"
        "# not have. Strip the project root in either spelling Git Bash gives it; a path",
        "# Make the path project-relative, as validate-assets.sh does. Callers may send\n"
        "# it ABSOLUTE, and a match on `/skills/` anywhere in it could fire on a user\n"
        "# global skills directory outside the project. Strip the project root; a path",
    )
    text = text.replace(
        "# Only act on files inside this project's .claude/skills/\n"
        'case "$REL_PATH" in\n'
        "    .claude/skills/*) ;;\n"
        "    *) exit 0 ;;\n"
        "esac\n\n"
        "# Extract skill name from path (.claude/skills/[skill-name]/SKILL.md)\n"
        'SKILL_NAME=$(echo "$REL_PATH" | grep -oE \'^\\.claude/skills/[^/]+\' | sed \'s|\\.claude/skills/||\')',
        "# Only act on files inside this project's skills/\n"
        'case "$REL_PATH" in\n'
        "    skills/*) ;;\n"
        "    *) exit 0 ;;\n"
        "esac\n\n"
        "# Extract skill name from path (skills/[skill-name]/SKILL.md)\n"
        'SKILL_NAME=$(echo "$REL_PATH" | grep -oE \'^skills/[^/]+\' | sed \'s|^skills/||\')',
    )
    text = _rewrite_hook_studio_paths(text)
    text = _clean_common_claude_prose(text)
    text = _quote_dsh_root_outside_quotes(text)
    return text


def _convert_session_start(raw: str) -> str:
    text = _replace_hook_preamble(raw, "session-start.sh")
    # Fix engine-reference check to match AGENTS.md and @<STUDIO>/engine-reference/<engine>/VERSION.md
    text = text.replace(
        """if [ -f project.yaml ] && [ -f CLAUDE.md ]; then
    ERI=$(grep -m1 -E '^@docs/engine-reference/[a-z]+/VERSION\\.md' CLAUDE.md 2>/dev/null \\
          | sed -n 's|^@docs/engine-reference/\\([a-z]*\\)/VERSION\\.md.*|\\1|p')""",
        """if [ -f project.yaml ] && [ -f AGENTS.md ]; then
    ERI=$(grep -m1 -E '^@(<STUDIO>|docs)/engine-reference/[a-z]+/VERSION\\.md' AGENTS.md 2>/dev/null \\
          | sed -nE 's#^@(<STUDIO>|docs)/engine-reference/([a-z]*)/VERSION\\.md.*#\\2#p')""",
    )
    text = text.replace(
        'echo "   CLAUDE.md imports        : docs/engine-reference/$ERI/VERSION.md"',
        'echo "   AGENTS.md imports        : <STUDIO>/engine-reference/$ERI/VERSION.md"',
    )
    # Pass --root "$PROJECT_ROOT" instead of --root . for clarity
    text = text.replace(
        'bash .claude/scripts/bug-stats.sh --root . tests/playtest production',
        'bash "$DSH_STUDIO_ROOT/scripts/bug-stats.sh" --root "$PROJECT_ROOT" tests/playtest production',
    )
    text = _rewrite_hook_studio_paths(text)
    text = _clean_common_claude_prose(text)
    text = _quote_dsh_root_outside_quotes(text)
    return text


def _convert_generic_hook(raw: str, name: str) -> str:
    text = _replace_hook_preamble(raw, name)
    # Use "$PROJECT_ROOT" when delegating to studio helper scripts.
    text = text.replace("bash .claude/scripts/", 'bash "$DSH_STUDIO_ROOT/scripts/')
    text = re.sub(
        r'bash "\$DSH_STUDIO_ROOT/scripts/([A-Za-z0-9_.-]+)',
        r'bash "$DSH_STUDIO_ROOT/scripts/\1"',
        text,
    )
    text = text.replace(' --root . ', ' --root "$PROJECT_ROOT" ')
    text = text.replace(' --root .\n', ' --root "$PROJECT_ROOT"\n')
    text = _rewrite_hook_studio_paths(text)
    text = _clean_common_claude_prose(text)
    # Clean stray duplicate quotes from comment substitutions.
    text = text.replace('""$DSH_STUDIO_ROOT/', '"$DSH_STUDIO_ROOT/')
    text = _quote_dsh_root_outside_quotes(text)
    return text


def convert_hooks(studio_root: Path, snapshot_root: Path) -> dict:
    """Convert all upstream .claude/hooks/*.sh into standalone DSH CLI guardrails."""
    studio_root = Path(studio_root)
    snapshot_root = Path(snapshot_root)
    src_dir = snapshot_root / ".claude" / "hooks"
    if not src_dir.is_dir():
        src_dir = studio_root / "hooks"
    dst_dir = studio_root / "hooks"
    dst_dir.mkdir(parents=True, exist_ok=True)

    converted = 0
    for src in sorted(src_dir.glob("*.sh")):
        name = src.name
        raw = src.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        if name == "validate-animloco-mcp.sh":
            out_txt = VALIDATE_ANIMLOCO_MCP_SH
        elif name == "detect-gaps.sh":
            out_txt = _convert_detect_gaps(raw)
        elif name == "update-check.sh":
            out_txt = _convert_update_check(raw)
        elif name == "yaml-helper.sh":
            out_txt = _convert_yaml_helper(raw)
        elif name == "validate-skill-change.sh":
            out_txt = _convert_validate_skill_change(raw)
        elif name == "session-start.sh":
            out_txt = _convert_session_start(raw)
        else:
            out_txt = _convert_generic_hook(raw, name)
        _write_exec(dst_dir / name, out_txt, source=src)
        converted += 1

    return {
        "hooks": converted,
        "standalone_cli": True,
        "animloco_port_range": "8011..8029",
    }


def _convert_agent_check(raw: str) -> str:
    text = raw
    text = text.replace(
        "# Usage: bash .claude/scripts/agent-check.sh [--agent <name>] [--skill <name>] [project-root]",
        '# Usage: bash "$DSH_UE_STUDIO_ROOT/scripts/agent-check.sh" [--agent <name>] [--skill <name>] [studio-root]',
    )
    text = text.replace(
        """if [ -n "$ROOT_ARG" ]; then
  ROOT="$ROOT_ARG"
else
  cd "$(dirname "$0")/../.." || { echo "agent-check: cannot reach repo root" >&2; exit 1; }
  # `pwd -W` (Git Bash) gives C:/... so the Windows Python below can open it.
  ROOT="$(pwd -W 2>/dev/null || pwd)"
fi

if [ ! -d "$ROOT/.claude/agents" ]; then
  echo "agent-check: no .claude/agents folder under $ROOT" >&2
  exit 1
fi""",
        """if [ -n "$ROOT_ARG" ]; then
  ROOT="$ROOT_ARG"
elif [ -n "${DSH_PROJECT_DIR:-}" ]; then
  ROOT="$DSH_PROJECT_DIR"
else
  ROOT="$(pwd -W 2>/dev/null || pwd)"
fi

if [ ! -d "$ROOT/agents" ]; then
  echo "agent-check: no agents folder under $ROOT (pass the studio root or run from it)" >&2
  exit 1
fi""",
    )
    text = text.replace('agent_dir = os.path.join(root, ".claude", "agents")', 'agent_dir = os.path.join(root, "agents")')
    text = text.replace('skill_dir = os.path.join(root, ".claude", "skills")', 'skill_dir = os.path.join(root, "skills")')
    text = text.replace(".claude/skills/", "skills/")
    text = text.replace(".claude/agents/", "agents/")
    text = text.replace("r\"AskUserQuestion\"", "r\"ask_user_question\"")
    text = text.replace(
        'NO_TOOL = re.compile(r"AskUserQuestion`? is not\\b|\\bno (?:question tool|`?AskUserQuestion`?)\\b|\\bwithout (?:a question tool|`?AskUserQuestion`?)", re.I)',
        'NO_TOOL = re.compile(r"ask_user_question`? is not\\b|\\bno (?:question tool|`?ask_user_question`?)\\b|\\bwithout (?:a question tool|`?ask_user_question`?)", re.I)',
    )
    text = text.replace(
        'r"\\bspawn|\\bsub-?agents?\\b|`Agent`|\\bAgent tool\\b|\\bsubagent_type\\b"',
        'r"\\bspawn|\\bsub-?agents?\\b|`Agent`|\\bAgent tool\\b|\\bsubagent\\b"',
    )
    text = text.replace(
        'pat = r"(?:`%s`|\\*\\*%s\\*\\*|subagent_type:\\s*%s\\b)" % ((re.escape(n),) * 3)',
        'pat = r"(?:`%s`|\\*\\*%s\\*\\*|role:\\s*%s\\b)" % ((re.escape(n),) * 3)',
    )
    text = text.replace("across 49 agent files", "across all agent files")
    text = text.replace("CLAUDE.md", "AGENTS.md")
    text = text.replace("project-root    defaults to the repo root", "studio-root     defaults to DSH_PROJECT_DIR or cwd (never plugin root)")
    text = _quote_dsh_root_outside_quotes(text)
    return text


def _convert_compat_inventory(raw: str) -> str:
    """Adapt compat-inventory.sh to scan DSH studio layout and DSH constructs."""
    _ = raw  # Raw upstream script is 100% Claude-layout specific; emit DSH equivalent.
    return """#!/usr/bin/env bash
# compat-inventory.sh — inventory DSH runtime constructs across a studio tree.
#
# Scans skills, agents, instruction files, rules, docs, and standalone CLI
# guardrail scripts, reporting counts per construct family.
#
# OBSERVATIONS, NEVER VERDICTS (AGENTS.md, "Helpers emit observations").
# Always exits 0 once it has scanned a valid studio/project root.
#
# Usage: bash "$DSH_UE_STUDIO_ROOT/scripts/compat-inventory.sh" [--skill <name> | --agent <name>] [studio-root]
#   --skill <name>  one skill's files only (SKILL.md and everything in its folder)
#   --agent <name>  one agent file only
#   studio-root     defaults to DSH_PROJECT_DIR or cwd (never plugin root)

set -u

SKILL_FILTER=""
AGENT_FILTER=""
ROOT_ARG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --skill|--agent)
      [ $# -ge 2 ] || { echo "compat-inventory: $1 needs a value" >&2; exit 2; }
      if [ "$1" = "--skill" ]; then SKILL_FILTER="$2"; else AGENT_FILTER="$2"; fi
      shift 2 ;;
    --skill=*) SKILL_FILTER="${1#--skill=}"; shift ;;
    --agent=*) AGENT_FILTER="${1#--agent=}"; shift ;;
    -h|--help) sed -n '2,/^$/p' "$0"; exit 0 ;;
    *) ROOT_ARG="$1"; shift ;;
  esac
done

if [ -n "$SKILL_FILTER" ] && [ -n "$AGENT_FILTER" ]; then
  echo "compat-inventory: give --skill or --agent, not both" >&2
  exit 2
fi

if [ -n "$ROOT_ARG" ]; then
  ROOT="$ROOT_ARG"
elif [ -n "${DSH_PROJECT_DIR:-}" ]; then
  ROOT="$DSH_PROJECT_DIR"
else
  ROOT="$(pwd -W 2>/dev/null || pwd)"
fi

if [ ! -d "$ROOT/skills" ] && [ ! -d "$ROOT/agents" ]; then
  echo "compat-inventory: no skills/ or agents/ folder under $ROOT (pass the studio root)" >&2
  exit 1
fi

PYBIN=""
for candidate in python python3 py; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)' >/dev/null 2>&1; then
      PYBIN="$candidate"; break
    fi
  fi
done
if [ -z "$PYBIN" ]; then
  echo "compat-inventory: no python 3 interpreter found (tried python, python3, py)" >&2
  exit 1
fi

"$PYBIN" - "$ROOT" "$SKILL_FILTER" "$AGENT_FILTER" <<'PYEOF'
import os
import re
import sys

root, skill_filter, agent_filter = sys.argv[1:4]

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

STATIC = [
    ("questions", "ask_user_question"),
    ("subagents", "subagent-tool"),
    ("subagents", "path:agents"),
    ("skill-loading", "var:DSH_UE_STUDIO_ROOT"),
    ("skill-loading", "path:skills"),
    ("shell-lines", "path:scripts"),
    ("instructions", "AGENTS.md"),
    ("instructions", "STUDIO.md"),
    ("instructions", "@import"),
    ("instructions", "rule-file"),
    ("instructions", "rule-paths"),
    ("instructions", "path:rules"),
    ("hooks", "var:DSH_PROJECT_DIR"),
    ("hooks", "path:hooks"),
    ("tools", "web_fetch"),
]
DYNAMIC = [
    ("hooks", "hook-payload"),
    ("hooks", "hook-answer"),
    ("frontmatter", "fm"),
    ("instructions", "shared-path"),
]
STATIC_FEATURE = {c: f for f, c in STATIC}

RX = {
    "ask_user_question": re.compile(r"\\bask_user_question\\b"),
    "subagent-tool": re.compile(r"\\bsubagent\\b|`Agent`|\\bAgent tool\\b"),
    "web_fetch": re.compile(r"\\bweb_fetch\\b"),
    "var:DSH_UE_STUDIO_ROOT": re.compile(r"\\$\\{?DSH_UE_STUDIO_ROOT\\}?"),
    "var:DSH_PROJECT_DIR": re.compile(r"\\$\\{?DSH_PROJECT_DIR\\}?"),
}
STUDIO_PATH = re.compile(r"(?:\\$DSH_UE_STUDIO_ROOT|<STUDIO>)/([A-Za-z0-9_.-]+)")
IMPORT = re.compile(r"(?:^|(?<=\\s))@([~\\w.-]*/[\\w./-]+|[\\w-]+\\.[A-Za-z]{1,5})\\b")
CODE_SPAN = re.compile(r"`[^`]*`")
HOOK_PAYLOAD = re.compile(r"\\b(tool_input|tool_name|tool_response|hook_event_name|session_id|agent_id|agent_type)\\b")
HOOK_ANSWER = re.compile(r"\\b(hookSpecificOutput|additionalContext|systemMessage)\\b|\\b(exit 2)\\b")
PATH_MAP = {"skills": "skill-loading", "agents": "subagents", "rules": "instructions",
            "hooks": "hooks", "scripts": "shell-lines"}
SKILL_PORTABLE = {"name", "description", "user-invocable", "disable-model-invocation", "metadata"}
AGENT_PORTABLE = {"name", "description"}


def read_lines(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read().splitlines()


def rel(path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def md_files(folder):
    out = []
    if not os.path.isdir(folder):
        return out
    for dirpath, dirs, files in os.walk(folder):
        dirs.sort()
        out.extend(os.path.join(dirpath, f) for f in sorted(files) if f.endswith(".md"))
    return out


found = set()


def add(feature, construct, path, line):
    found.add((feature, construct.replace(" ", "_"), rel(path), line))


def frontmatter_lines(lines):
    if not lines or lines[0].strip() != "---":
        return []
    out = []
    for n in range(1, len(lines)):
        if lines[n].strip() == "---":
            return out
        m = re.match(r"^([A-Za-z][\\w-]*):(.*)$", lines[n])
        if m:
            out.append((n + 1, m.group(1), m.group(2).strip()))
    return []


def imports_in(lines):
    out, fenced = [], False
    for n, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        for target in IMPORT.findall(CODE_SPAN.sub("", line)):
            out.append((n, target))
    return out


def scan_text(path, lines, imports=False):
    if imports:
        for n, _ in imports_in(lines):
            add("instructions", "@import", path, n)
    for n, line in enumerate(lines, start=1):
        for name, rx in RX.items():
            if rx.search(line):
                add(STATIC_FEATURE[name], name, path, n)
        for seg in STUDIO_PATH.findall(line):
            seg = seg.rstrip(".")
            if not seg:
                continue
            if seg in PATH_MAP:
                add(PATH_MAP[seg], "path:" + seg, path, n)
            else:
                add("instructions", "shared-path:" + seg, path, n)


skill_dir = os.path.join(root, "skills")
skills = {}
if os.path.isdir(skill_dir):
    for d in sorted(os.listdir(skill_dir)):
        if os.path.isfile(os.path.join(skill_dir, d, "SKILL.md")):
            skills[d] = md_files(os.path.join(skill_dir, d))

agent_dir = os.path.join(root, "agents")
agents = {}
if os.path.isdir(agent_dir):
    for f in sorted(os.listdir(agent_dir)):
        if f.endswith(".md"):
            agents[f[:-3]] = os.path.join(agent_dir, f)

instr_files = [
    p for p in (
        os.path.join(root, "AGENTS.md"),
        os.path.join(root, "AGENTS.local.md"),
        os.path.join(root, "STUDIO.md"),
    ) if os.path.isfile(p)
]
rule_files = md_files(os.path.join(root, "rules"))
doc_files = md_files(os.path.join(root, "docs"))
hook_dir = os.path.join(root, "hooks")
hook_files = [
    os.path.join(hook_dir, f) for f in sorted(os.listdir(hook_dir)) if f.endswith(".sh")
] if os.path.isdir(hook_dir) else []

if skill_filter:
    picked_skills = {skill_filter: skills[skill_filter]} if skill_filter in skills else {}
    picked_agents, read_instr, read_rules, read_docs, read_hooks = {}, [], [], [], []
elif agent_filter:
    picked_agents = {agent_filter: agents[agent_filter]} if agent_filter in agents else {}
    picked_skills, read_instr, read_rules, read_docs, read_hooks = {}, [], [], [], []
else:
    picked_skills, picked_agents = skills, agents
    read_instr, read_rules, read_docs, read_hooks = instr_files, rule_files, doc_files, hook_files

for name, files in picked_skills.items():
    for path in files:
        lines = read_lines(path)
        scan_text(path, lines)
        if os.path.basename(path) == "SKILL.md" and os.path.dirname(path) == os.path.join(skill_dir, name):
            for n, key, _ in frontmatter_lines(lines):
                if key not in SKILL_PORTABLE:
                    add("frontmatter", "fm:" + key, path, n)

for name, path in picked_agents.items():
    lines = read_lines(path)
    scan_text(path, lines)
    for n, key, _ in frontmatter_lines(lines):
        if key not in AGENT_PORTABLE:
            add("frontmatter", "fm:" + key, path, n)

for path in read_instr:
    lines = read_lines(path)
    base = os.path.basename(path)
    if base in ("AGENTS.md", "STUDIO.md"):
        add("instructions", base, path, 1)
    scan_text(path, lines, imports=True)
for path in read_rules:
    lines = read_lines(path)
    add("instructions", "rule-file", path, 1)
    scan_text(path, lines)
    for n, key, _ in frontmatter_lines(lines):
        if key == "paths":
            add("instructions", "rule-paths", path, n)
for path in read_docs:
    scan_text(path, read_lines(path))
for path in read_hooks:
    for n, line in enumerate(read_lines(path), start=1):
        for name, rx in RX.items():
            if name.startswith("var:") and rx.search(line):
                add(STATIC_FEATURE[name], name, path, n)
        for field in HOOK_PAYLOAD.findall(line):
            add("hooks", "hook-payload:" + field, path, n)
        for token, exit2 in HOOK_ANSWER.findall(line):
            add("hooks", "hook-answer:" + (token or "exit-2"), path, n)

n_skill_files = sum(len(v) for v in picked_skills.values())
read_count = n_skill_files + len(picked_agents) + len(read_instr) + len(read_rules) + len(read_docs) + len(read_hooks)
print("ROOT: %s" % root)
print("FILES: skills=%d skill_files=%d agents=%d instructions=%d docs=%d hooks=%d"
      % (len(picked_skills), n_skill_files, len(picked_agents), len(read_instr) + len(read_rules),
         len(read_docs), len(read_hooks)))
print("FOUND_LINES: %d in %d of %d files read" % (len(found), len({f[2] for f in found}), read_count))
if skill_filter and skill_filter not in skills:
    print("NOT FOUND: skill %s is not a folder in skills/" % skill_filter)
if agent_filter and agent_filter not in agents:
    print("NOT FOUND: agent %s is not a file in agents/" % agent_filter)

counts = {}
for feature, construct, path, _ in found:
    c = counts.setdefault((feature, construct), [set(), 0])
    c[0].add(path)
    c[1] += 1
rows = {(f, c): (len(v[0]), v[1]) for (f, c), v in counts.items()}
for feature, construct in STATIC:
    rows.setdefault((feature, construct), (0, 0))
for feature, family in DYNAMIC:
    if not any(c.startswith(family + ":") and c not in STATIC_FEATURE for (_, c) in rows):
        rows[(feature, family + ":*")] = (0, 0)
for (feature, construct), (nf, nh) in sorted(rows.items()):
    print("COUNT: %s %s files=%d hits=%d" % (feature, construct, nf, nh))
for feature, construct, path, line in sorted(found, key=lambda f: (f[2], f[3], f[0], f[1])):
    print("FOUND: %s %s %s:%d" % (feature, construct, path, line))
PYEOF
exit 0
"""


def _convert_skill_lint(raw: str) -> str:
    text = raw
    text = text.replace(
        "# Usage: bash .claude/scripts/skill-lint.sh <name>|all [--root DIR]",
        '# Usage: bash "$DSH_UE_STUDIO_ROOT/scripts/skill-lint.sh" <name>|all [--root DIR]',
    )
    text = text.replace(
        "defaults to the repo this script is in",
        "defaults to DSH_PROJECT_DIR or cwd (never plugin root)",
    )
    text = text.replace(".claude/skills", "skills")
    text = text.replace(
        """if [ -n "$ROOT_ARG" ]; then
  cd "$ROOT_ARG" 2>/dev/null || { echo "skill-lint: cannot read root $ROOT_ARG" >&2; exit 1; }
else
  cd "$HERE/../.." 2>/dev/null || { echo "skill-lint: cannot reach the repo root" >&2; exit 1; }
fi""",
        """if [ -n "$ROOT_ARG" ]; then
  cd "$ROOT_ARG" 2>/dev/null || { echo "skill-lint: cannot read root $ROOT_ARG" >&2; exit 1; }
elif [ -n "${DSH_PROJECT_DIR:-}" ]; then
  cd "$DSH_PROJECT_DIR" 2>/dev/null || { echo "skill-lint: cannot read root $DSH_PROJECT_DIR" >&2; exit 1; }
fi""",
    )
    # Parse nested `metadata:` frontmatter keys (argument-hint, allowed-tools, etc.)
    old_fm_parse = """      if (infm) {
        if (l == "---") { infm = 0; fmstate = (fmstate == "bad" ? "bad" : "ok"); continue }
        if (trim(l) == "" || substr(trim(l), 1, 1) == "#") continue
        if (substr(l, 1, 1) == " " || substr(l, 1, 1) == "\\t" || substr(l, 1, 2) == "- ") {
          if (curkey != "") fmv[curkey] = fmv[curkey] " " trim(l)
          continue
        }
        p = index(l, ":")
        if (p < 2 || substr(l, 1, 1) == "#") { if (fmstate != "bad") { badline = n; fmstate = "bad" } ; continue }
        curkey = substr(l, 1, p - 1); sub(/[ \\t]+$/, "", curkey)
        fmv[curkey] = trim(substr(l, p + 1))
        continue
      }"""
    new_fm_parse = """      if (infm) {
        if (l == "---") { infm = 0; fmstate = (fmstate == "bad" ? "bad" : "ok"); continue }
        if (trim(l) == "" || substr(trim(l), 1, 1) == "#") continue
        if (substr(l, 1, 1) == " " || substr(l, 1, 1) == "\\t" || substr(l, 1, 2) == "- ") {
          match(l, /^[ \\t]*/); lind = RLENGTH
          if (curkey == "metadata" && (metaind == 0 || lind == metaind) && match(l, /^[ \\t]+[A-Za-z][A-Za-z0-9_-]*:/)) {
            if (metaind == 0) metaind = lind
            subline = trim(l)
            sp = index(subline, ":")
            subkey = substr(subline, 1, sp - 1); sub(/[ \\t]+$/, "", subkey)
            subval = trim(substr(subline, sp + 1))
            if (!(subkey in fmv)) fmv[subkey] = subval
            cursub = subkey
          } else if (curkey == "metadata" && cursub != "") {
            fmv[cursub] = fmv[cursub] " " trim(l)
          } else if (curkey != "") {
            fmv[curkey] = fmv[curkey] " " trim(l)
          }
          continue
        }
        p = index(l, ":")
        if (p < 2 || substr(l, 1, 1) == "#") { if (fmstate != "bad") { badline = n; fmstate = "bad" } ; continue }
        curkey = substr(l, 1, p - 1); sub(/[ \\t]+$/, "", curkey)
        cursub = ""; metaind = 0
        fmv[curkey] = trim(substr(l, p + 1))
        continue
      }"""
    if old_fm_parse not in text:
        raise ValueError("skill-lint.sh frontmatter parser block changed")
    text = text.replace(old_fm_parse, new_fm_parse, 1)
    text = text.replace("curkey = \"\"", "curkey = \"\"; cursub = \"\"; metaind = 0", 1)
    # Keep metadata fields note clear
    text = text.replace(
        "#   - frontmatter is SKILL.md's, between the first two `---` lines; fields are\n#     top-level `key:` lines",
        "#   - frontmatter is SKILL.md's, between the first two `---` lines; reads both\n#     top-level `key:` lines and nested `metadata:` keys (DSH layout)",
    )
    text = text.replace('"Helpers in .claude/scripts/"', '"Helpers in scripts/"')
    text = text.replace("CLAUDE.md", "AGENTS.md")
    text = _quote_dsh_root_outside_quotes(text)
    return text


def _convert_generic_script(raw: str, name: str) -> str:
    text = raw

    # Always derive STUDIO_ROOT cleanly when a script needs bundled docs/templates/hooks.
    needs_studio_root = bool(
        re.search(r"\.claude/(docs|templates|rules|hooks|scripts)/", text)
        and name not in {"yaml-get.awk"}
    )
    if name == "yaml-get.awk":
        text = text.replace(
            "#   YG_PATH=project.stage awk -f .claude/scripts/yaml-get.awk project.yaml",
            '#   YG_PATH=project.stage awk -f "$DSH_UE_STUDIO_ROOT/scripts/yaml-get.awk" project.yaml',
        )
        return text

    # Script-specific targeted fixes first
    if name == "project-coherence.sh":
        text = text.replace(
            'ROOT="$(cd "$(dirname "$0")/../.." && pwd)"\n'
            'if [ -n "${CLAUDE_PROJECT_DIR:-}" ] && [ -f "$CLAUDE_PROJECT_DIR/project.yaml" ]; then\n'
            '  ROOT="$CLAUDE_PROJECT_DIR"\nfi',
            'ROOT="${DSH_PROJECT_DIR:-$PWD}"\n'
            'if [ -n "${DSH_PROJECT_DIR:-}" ] && [ -d "$DSH_PROJECT_DIR" ]; then\n'
            '  ROOT="$(cd "$DSH_PROJECT_DIR" 2>/dev/null && pwd)"\nfi',
        )
    elif name == "story-status.sh":
        text = text.replace(
            '#   !`bash "${CLAUDE_SKILL_DIR}/../../scripts/story-status.sh"`',
            '#   bash "$DSH_UE_STUDIO_ROOT/scripts/story-status.sh"',
        )
        text = text.replace(
            "# Reads the same files and Status formats as statusline.sh's story count",
            "# Reads project story files and their Status headers (observation only)",
        )
        text = text.replace(
            'cd "$(dirname "${BASH_SOURCE[0]}")/../.." 2>/dev/null || { echo "STORIES      none"; exit 0; }',
            'cd "${DSH_PROJECT_DIR:-$PWD}" 2>/dev/null || { echo "STORIES      none"; exit 0; }',
        )
    elif name == "write-guard.sh":
        text = text.replace(
            "# (.claude/rules/agent-memory.md); they are not the subagent exception.",
            "# (project notes; see DSH runtime note in studio rules); they are not the subagent exception.",
        )
        text = text.replace(
            ".claude/agent-memory/*|production/session-state/active.md) return 0 ;;",
            "production/notes/*|production/session-state/active.md) return 0 ;;",
        )
    elif name == "code-markers.sh":
        text = text.replace(
            "(session-start, statusline, project-state, detect-gaps,",
            "(session-start, project-state, detect-gaps,",
        )
    elif name == "migrate-v1-config.sh":
        text = text.replace(
            'REPO="$(cd "$(dirname "$0")/../.." && pwd)"',
            'REPO="${DSH_PROJECT_DIR:-$PWD}"',
        )
        text = text.replace(
            "# Skills pass `specialists.*` straight to the Agent tool as a subagent_type, so",
            "# Skills pass `specialists.*` straight to the subagent tool as a role preset, so",
        )
        text = text.replace('TP=".claude/docs/technical-preferences.md"', 'TP="docs/technical-preferences.md"')
        text = text.replace(
            'echo "# Generated by .claude/scripts/migrate-v1-config.sh"',
            'echo "# Generated by scripts/migrate-v1-config.sh"',
        )
        text = text.replace(
            'echo "Generated by \\`.claude/scripts/migrate-v1-config.sh\\`."',
            'echo "Generated by \\`scripts/migrate-v1-config.sh\\`."',
        )
        text = text.replace(
            'echo "\\`bash .claude/scripts/migrate-v1-config.sh --finalize\\` when satisfied."',
            'echo "\\`bash \\"$DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh\\" --finalize\\` when satisfied."',
        )
        text = text.replace(
            'echo "(\\`.claude/docs/config-resolution.md\\`): \\`modes.rigor\\`, \\`modes.workflow\\`,"',
            'echo "(\\`<STUDIO>/docs/config-resolution.md\\`): \\`modes.rigor\\`, \\`modes.workflow\\`,"',
        )
        text = text.replace(
            'echo "  bash .claude/scripts/migrate-v1-config.sh --finalize"',
            'echo "  bash \\"$DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh\\" --finalize"',
        )
    elif name == "project-state.sh":
        text = text.replace('LEGACY=".claude/docs/technical-preferences.md"', 'LEGACY="docs/technical-preferences.md"')
    elif name == "artifact-check.sh":
        text = text.replace(
            'CATALOG="$ROOT/.claude/docs/workflow-catalog.yaml"',
            'CATALOG="$ROOT/docs/workflow-catalog.yaml"\n[ -f "$CATALOG" ] || CATALOG="$STUDIO_ROOT/docs/workflow-catalog.yaml"',
        )
    elif name == "adr-status.sh":
        text = text.replace(
            'TEMPLATE=".claude/docs/templates/architecture-decision-record.md"',
            'TEMPLATE="$STUDIO_ROOT/docs/templates/architecture-decision-record.md"',
        )
    elif name == "session-state.sh":
        text = text.replace(
            'TEMPLATE=".claude/docs/templates/session-state.md"',
            'TEMPLATE="$STUDIO_ROOT/docs/templates/session-state.md"',
        )
    elif name == "rotate-session-state.sh":
        text = text.replace(
            'echo "  Re-create the file from .claude/docs/templates/session-state.md first."',
            'echo "  Re-create the file from $STUDIO_ROOT/docs/templates/session-state.md first."',
        )
    elif name == "set-stage.sh":
        text = text.replace(
            'echo "# Schema: grep the \\`## <key>\\` section of .claude/docs/effects-map.md —"',
            'echo "# Schema: grep the \\`## <key>\\` section of $STUDIO_ROOT/docs/effects-map.md —"',
        )

    # Generic plugin-root fallback replacement across all remaining scripts:
    # NEVER cd to dirname($0)/../.. or $HERE/../.. as the project root!
    text = re.sub(
        r'cd "\$\(dirname "\$0"\)/\.\./\.\." 2>/dev/null \|\| \{[^}]+\}',
        'cd "${DSH_PROJECT_DIR:-$PWD}" 2>/dev/null || { echo "' + name.removesuffix(".sh") + ': cannot read project root" >&2; exit 1; }',
        text,
    )
    text = re.sub(
        r'cd "\$\(dirname "\$0"\)/\.\./\.\." \|\| \{[^}]+\}',
        'cd "${DSH_PROJECT_DIR:-$PWD}" || { echo "' + name.removesuffix(".sh") + ': cannot read project root" >&2; exit 1; }',
        text,
    )
    text = re.sub(
        r'cd "\$HERE/\.\./\.\." 2>/dev/null \|\| \{[^}]+\}',
        'cd "${DSH_PROJECT_DIR:-$PWD}" 2>/dev/null || { echo "' + name.removesuffix(".sh") + ': cannot read project root" >&2; exit 1; }',
        text,
    )
    text = re.sub(
        r'cd "\$\(dirname "\$0"\)/\.\./\.\." \|\| exit 1',
        'cd "${DSH_PROJECT_DIR:-$PWD}" || exit 1',
        text,
    )

    if needs_studio_root and 'STUDIO_ROOT=' not in text:
        lines = text.splitlines()
        insert_at = 1 if lines and lines[0].startswith("#!") else 0
        # Insert after leading comment header block to keep `--help` sed ranges intact!
        while insert_at < len(lines) and (lines[insert_at].startswith("#") or not lines[insert_at].strip()):
            insert_at += 1
        lines.insert(insert_at, 'STUDIO_ROOT="${DSH_UE_STUDIO_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"')
        text = "\n".join(lines) + "\n"

    # Rewrite remaining .claude/... references cleanly
    text = text.replace('"Helpers in .claude/scripts/"', '"Helpers in scripts/"')
    text = text.replace(".claude/docs/technical-preferences.md", "docs/technical-preferences.md")
    text = re.sub(
        r'\.claude/((?:scripts|hooks|docs|rules|skills|agents)/[A-Za-z0-9_./-]+)',
        lambda m: '"$DSH_UE_STUDIO_ROOT/' + m.group(1) + '"',
        text,
    )
    # Keep markdown backticks clean in comment strings without touching heredocs or bash code
    text = re.sub(r'^(\s*#.*)"`(\$DSH_UE_STUDIO_ROOT/[^"`]+)`', r'\1`"\2"`', text, flags=re.M)
    text = text.replace("CLAUDE_PROJECT_DIR", "DSH_PROJECT_DIR")
    text = text.replace("CLAUDE_SKILL_DIR", "DSH_UE_STUDIO_ROOT")
    text = text.replace("CLAUDE.local.md", "AGENTS.local.md")
    text = text.replace("CLAUDE.md", "AGENTS.md")
    text = _quote_dsh_root_outside_quotes(text)
    return text


def convert_scripts(studio_root: Path, snapshot_root: Path) -> dict:
    """Convert all upstream .claude/scripts/* files to DSH layout and quoting."""
    studio_root = Path(studio_root)
    snapshot_root = Path(snapshot_root)
    src_dir = snapshot_root / ".claude" / "scripts"
    if not src_dir.is_dir():
        src_dir = studio_root / "scripts"
    dst_dir = studio_root / "scripts"
    dst_dir.mkdir(parents=True, exist_ok=True)

    converted = 0
    for src in sorted(p for p in src_dir.iterdir() if p.is_file()):
        name = src.name
        raw = src.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        if name == "agent-check.sh":
            out_txt = _convert_agent_check(raw)
        elif name == "compat-inventory.sh":
            out_txt = _convert_compat_inventory(raw)
        elif name == "skill-lint.sh":
            out_txt = _convert_skill_lint(raw)
        else:
            out_txt = _convert_generic_script(raw, name)
        _write_exec(dst_dir / name, out_txt, source=src)
        converted += 1

    return {
        "scripts": converted,
        "plugin_root_fallback_removed": True,
    }
