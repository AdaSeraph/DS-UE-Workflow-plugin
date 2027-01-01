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
  printf 'AnimLoco MCP guard blocked this command: %s\n' "$1" >&2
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
      sed -n '3,21p' "$0" | sed 's/^# \{0,1\}//'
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
        sys.stderr.write("malformed JSON payload containing tool_input/command\n")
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
# - Strips `#...` comments ONLY when unquoted and starting a word, up to \n.
# - Extracts unquoted and double-quoted `$(...)` (nested, stack-based),
#   unquoted process substitutions `<(...)` / `>(...)`, and backtick `` `...` ``
#   (worklist-based, handling `\`` escapes) as independent command segments,
#   replacing them in the outer segment with a neutral marker.
# - Handles ANSI-C single quoting `$'...'` (backslash escapes including \xHH,
#   \OOO, \uHHHH, \UHHHHHHHH, and \cX, decoded via POSIX awk for heredoc
#   delimiters, coproc names, and --port flags), heredocs `<<` / `<<-` (quoted
#   and unquoted; ignoring `<<<` here-strings) with FIFO per-frame queuing,
#   unquoted `\`+newline continuations, same-line `DELIM)` closing inside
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
# - Splits segments on unquoted, unescaped `&&`, `||`, `;`, `|`, `&`, and \n
#   (joining non-single-quoted backslash + newline continuations).
CMD_SEGMENTS=$(printf '%s\n' "$COMMAND" | LC_ALL=C awk '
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
  if (NR == 1) { full = $0 } else { full = full "\n" $0 }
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
    nl = split(src, lines, "\n")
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
          bt_buf = bt_buf "\n"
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

  if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])build\.(bat|cmd)([^a-z0-9_.-]|$)|(^|[^a-z0-9_.-])runuat(\.(bat|cmd|exe|sh))?([[:space:]"'"'"'](.*[[:space:]"'"'"'])?)buildplugin([^a-z0-9_.-]|$)'; then
    printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-module=animbuildruntime([[:space:]"'"'"']|$)' || block "build must include exact -Module=AnimBuildRuntime"
    printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-module=animbuildeditor([[:space:]"'"'"']|$)' || block "build must include exact -Module=AnimBuildEditor"
    printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-waitmutex([[:space:]"'"'"']|$)' || block "build must include exact -WaitMutex"
    printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[[:space:]"'"'"'])-nohotreloadfromide([[:space:]"'"'"']|$)' || block "build must include exact -NoHotReloadFromIDE"
  fi

  if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])safe_ubt_build\.py([^a-z0-9_.-]|$)'; then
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
    done < <(printf '%s\n' "$seg" | LC_ALL=C awk '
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
      SB_MODS=$(printf '%s\n' "$seg_low" | LC_ALL=C awk '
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
      printf '%s\n' "$SB_MODS" | LC_ALL=C grep -qx 'animbuildruntime' || block "safe_ubt_build.py must include exact --module AnimBuildRuntime"
      printf '%s\n' "$SB_MODS" | LC_ALL=C grep -qx 'animbuildeditor' || block "safe_ubt_build.py must include exact --module AnimBuildEditor"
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
    case "$val" in '"'* ) val="${val#\"}" ;; "'"* ) val="${val#\'}" ;; esac
    case "$val" in *'"' ) val="${val%\"}" ;; *"'" ) val="${val%\'}" ;; esac
    is_animloco_port "$val" || block "MCP editor commands must use isolated port 8011..8029 (found '$val')"
    if [ -z "$FIRST_PORT" ]; then
      FIRST_PORT="$val"
    elif [ "$val" != "$FIRST_PORT" ]; then
      block "conflicting ModelContextProtocolPort values ($FIRST_PORT vs $val)"
    fi
  done < <(printf '%s\n' "$CMD_LOWER" | LC_ALL=C grep -oE 'modelcontextprotocolport=[^[:space:];|&<>()]*')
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
  if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])(taskkill(\.exe)?|stop-process)([^a-z0-9_.-]|$)' && printf '%s' "$seg_low" | LC_ALL=C grep -qF 'unrealeditor'; then
    if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])taskkill(\.exe)?([^a-z0-9_.-]|$).*([/-]im([[:space:]]+|[=:]|["'"'"'])["'"'"']*unrealeditor)'; then
      block "taskkill /IM UnrealEditor is forbidden; stop only by exact PID/command line for port 8011..8029"
    fi
    if printf '%s' "$seg_low" | LC_ALL=C grep -qE '(^|[^a-z0-9_.-])taskkill(\.exe)?([^a-z0-9_.-]|$).*([/-]fi([[:space:]]+|[=:]|["'"'"']))'; then
      block "taskkill /FI targeting UnrealEditor is forbidden; stop only by exact PID/command line for port 8011..8029"
    fi
    STOP_PORT=""
    if printf '%s' "$seg_low" | LC_ALL=C grep -qF 'modelcontextprotocolport='; then
      while IFS= read -r tok; do
        [ -n "$tok" ] || continue
        val="${tok#*=}"
        case "$val" in '"'* ) val="${val#\"}" ;; "'"* ) val="${val#\'}" ;; esac
        case "$val" in *'"' ) val="${val%\"}" ;; *"'" ) val="${val%\'}" ;; esac
        is_animloco_port "$val" || block "stop UnrealEditor by an exact -ModelContextProtocolPort=<8011..8029> command line"
        STOP_PORT="$val"
      done < <(printf '%s\n' "$seg_low" | LC_ALL=C grep -oE 'modelcontextprotocolport=[^[:space:];|&<>()]*')
    fi
    is_animloco_port "$STOP_PORT" || block "stop UnrealEditor by an exact -ModelContextProtocolPort=<8011..8029> command line"
  fi
done <<< "$CMD_SEGMENTS"

exit 0
