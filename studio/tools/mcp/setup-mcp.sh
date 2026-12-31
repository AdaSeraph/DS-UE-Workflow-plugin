#!/usr/bin/env bash
# setup-mcp.sh — opt this machine's copy of an Unreal project into MCP channels for DSH.
#
# The repository ships with no project MCP plugins enabled. DSH predeclares three
# deterministic HTTP server rows in cordis.patch.yml (unreal-mcp:8000, animloco:8017,
# als-agent-bridge:8012 — all disabled: true by default). This installer manages the
# Unreal-side project files, tracks its own bookkeeping at
# $DSH_HOME/ue-studio-mcp-installer-state.json, and generates DSH config snippets
# (cordis.patch.yml YAML or Settings JSON) via `dsh-config` for local-path stdio
# channels or custom ports. It asks before every write, prints what changed, and
# names every step it skipped.
#
# Background: /ue5-mcp §0 (Epic's server) and §0b (ue-mcp),
# skills/ue5-mcp/references/{epic-server-setup,ue-mcp-server}.md.
#
# Usage: bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" [command] [options]
#   (no command)       interactive menu (status first)
#   status             show what is configured now; changes nothing
#   dsh-config         emit DSH cordis.patch.yml YAML or Settings JSON to stdout
#                      (supports stdio channels ue-mcp, anim-dump, unreal-mcp-proxy
#                      and HTTP channels unreal-mcp, animloco, als-agent-bridge)
#   epic               Epic's official server (UE 5.8+): enable ModelContextProtocol +
#                      AllToolsets in the .uproject, auto-start it in per-user editor
#                      INI config, record `unreal-mcp` in DSH installer state
#   ue-mcp             ue-mcp (UE 5.4–5.8): copy docs/templates/ue-mcp.yml if absent,
#                      run `npx ue-mcp init` with studio flags, import the entry into
#                      DSH installer state (use `dsh-config` to add to DSH)
#   vibeue             VibeUE (UE 5.8+, on Epic's server): copy tools/unreal-plugins/VibeUE
#                      into <project>/Plugins/VibeUE and enable it in the .uproject
#   blueprint-dump     BlueprintDumpTool (UE 5.4–5.8): copy tools/unreal-plugins/BlueprintDumpTool
#                      into <project>/Plugins and enable it (DumpAnimBP / DumpBP console commands)
#   animloco           AnimLoco animation architecture MCP plugin: deploy via copy (default)
#                      or --junction, then enable it in the .uproject (default port 8017)
#   anim-dump          clone chongdashu/unreal-mcp at pinned commit (--host-dir), apply
#                      tools/anim-dump/patch-host.mjs, copy UnrealMCP plugin and enable it,
#                      record `anim-dump` in DSH installer state (needs git, uv, blueprint-dump)
#   install            install the studio's MCP set for this project's engine, in order:
#                      UE 5.8+ -> epic, vibeue, blueprint-dump, animloco
#                      UE 5.4–5.7 -> ue-mcp, blueprint-dump
#                      --with-anim-dump appends anim-dump; --channels a,b,... picks explicitly
#   remove <channel>   remove epic|ue-mcp|anim-dump from DSH installer state (epic: auto-start off)
#                      or disable vibeue|blueprint-dump|animloco|anim-dump in the .uproject;
#                      plugin folders and host clones stay on disk
#
# Options:
#   --project <path>        the .uproject or its folder (default: unique *.uproject in cwd)
#   --port <n>              Epic server port (default 8000, range 1..65535)
#   --animloco-port <n>     AnimLoco port (default 8017, isolated range 8011..8029)
#   --als-port <n>          ALSAgentBridge port (default 8012, isolated range 8011..8029)
#   --proxy                 epic/dsh-config: use Epic's stdio proxy from the engine
#   --engine <root>         engine root for --proxy (default: engine-path.local pin)
#   --version <x.y.z>       ue-mcp version (default: studio pin 1.4.11)
#   --ue <5.N>              install: engine version when .uproject uses a GUID/source build
#   --channels <list>       install/dsh-config: comma-separated channels (dsh-config also accepts 'all')
#   --format <yaml|json>    dsh-config: output format (default: yaml)
#   --with-anim-dump        install: append anim-dump to the per-version set
#   --host-dir <dir>        anim-dump/dsh-config: host clone path (default: <project>/.studio-mcp/unreal-mcp)
#   --copy                  animloco: copy plugin into host project (default)
#   --junction              animloco: create NTFS junction to tools/unreal-plugins/AnimLoco (Windows)
#   --dry-run               show what would change; write nothing
#   --yes, -y               approve every write without asking (pass only after user approval)
#   -h, --help              show this text
#
# Needs: bash (Git Bash on Windows), Node.js 20+; anim-dump also needs git and uv.
# Exit: 0 done, 1 not done or partly done, 2 usage.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${DSH_UE_STUDIO_ROOT:-$(cd "$HERE/../.." && pwd)}"
PROJECT_CWD="${PWD}"
JSONTOOL="$HERE/lib/mcp-json.mjs"
DSHCONFIGTOOL="$HERE/lib/dsh-mcp-config.mjs"
TEMPLATE="$ROOT/docs/templates/ue-mcp.yml"
ENGINE_PIN="$ROOT/engine-reference/unreal/engine-path.local"
MCPJSON="${DSH_HOME:-$HOME/.dsh}/ue-studio-mcp-installer-state.json"
UEMCP_PIN="1.4.11"
EPIC_SECTION="[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]"
VIBEUE_SRC="$ROOT/tools/unreal-plugins/VibeUE"
BPDUMP_SRC="$ROOT/tools/unreal-plugins/BlueprintDumpTool"
ANIMLOCO_SRC="$ROOT/tools/unreal-plugins/AnimLoco"
ANIMLOCO_SYNC="$ROOT/tools/anim-build/sync_animloco_plugin.py"
HOST_REPO="https://github.com/chongdashu/unreal-mcp"
HOST_SHA="4e5f00da50733190481311e254d16d137a84ef33"   # tools/anim-dump/patch-host.mjs HOST_COMMIT
PATCHER="$ROOT/tools/anim-dump/patch-host.mjs"
UEMCP_SKILLS="ue-mcp-workflow ue-mcp-blueprint ue-mcp-niagara ue-mcp-animation ue-mcp-native-cpp ue-mcp-epic-routing"

CMD="" TARGET="" PROJECT="" PORT=8000 PORT_SET=0
ALS_PORT=8012 ALS_PORT_SET=0 ANIMLOCO_PORT=8017 ANIMLOCO_PORT_SET=0
PROXY=0 ENGINE="" VERSION="$UEMCP_PIN" FORMAT="yaml" FORMAT_SET=0 DRY=0 YES=0
UE_OVERRIDE="" CHANNELS="" CHANNELS_SET=0 WITH_ANIM=0 HOST_DIR="" HOST_DIR_SET=0
ANIMLOCO_MODE="copy"
PLANNED=""   # install: channels earlier in the run (a dry run counts them as done)
SKIPPED=0 FAILED=0 CHANGED=""

usage() { awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "${BASH_SOURCE[0]}"; }
say()  { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }
skip() { printf '   SKIPPED: %s\n' "$*"; SKIPPED=$((SKIPPED + 1)); }
bad()  { printf '   FAILED: %s\n' "$*"; FAILED=$((FAILED + 1)); }
die()  { printf 'setup-mcp: %s\n' "$1" >&2; exit "${2:-1}"; }
changed() { CHANGED="$CHANGED $1"; }

while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --project) [ $# -ge 2 ] || die "--project needs a value" 2; PROJECT="$2"; shift ;;
    --project=*) PROJECT="${1#*=}" ;;
    --port) [ $# -ge 2 ] || die "--port needs a value" 2; PORT="$2"; PORT_SET=1; shift ;;
    --port=*) PORT="${1#*=}"; PORT_SET=1 ;;
    --als-port) [ $# -ge 2 ] || die "--als-port needs a value" 2; ALS_PORT="$2"; ALS_PORT_SET=1; shift ;;
    --als-port=*) ALS_PORT="${1#*=}"; ALS_PORT_SET=1 ;;
    --animloco-port) [ $# -ge 2 ] || die "--animloco-port needs a value" 2; ANIMLOCO_PORT="$2"; ANIMLOCO_PORT_SET=1; shift ;;
    --animloco-port=*) ANIMLOCO_PORT="${1#*=}"; ANIMLOCO_PORT_SET=1 ;;
    --engine) [ $# -ge 2 ] || die "--engine needs a value" 2; ENGINE="$2"; shift ;;
    --engine=*) ENGINE="${1#*=}" ;;
    --version) [ $# -ge 2 ] || die "--version needs a value" 2; VERSION="$2"; shift ;;
    --version=*) VERSION="${1#*=}" ;;
    --format) [ $# -ge 2 ] || die "--format needs a value" 2; FORMAT="$2"; FORMAT_SET=1; shift ;;
    --format=*) FORMAT="${1#*=}"; FORMAT_SET=1 ;;
    --proxy) PROXY=1 ;;
    --ue) [ $# -ge 2 ] || die "--ue needs a value" 2; UE_OVERRIDE="$2"; shift ;;
    --ue=*) UE_OVERRIDE="${1#*=}" ;;
    --channels) [ $# -ge 2 ] || die "--channels needs a value" 2; CHANNELS="$2"; CHANNELS_SET=1; shift ;;
    --channels=*) CHANNELS="${1#*=}"; CHANNELS_SET=1 ;;
    --with-anim-dump) WITH_ANIM=1 ;;
    --copy) ANIMLOCO_MODE="copy" ;;
    --junction) ANIMLOCO_MODE="junction" ;;
    --host-dir) [ $# -ge 2 ] || die "--host-dir needs a value" 2; HOST_DIR="$2"; HOST_DIR_SET=1; shift ;;
    --host-dir=*) HOST_DIR="${1#*=}"; HOST_DIR_SET=1 ;;
    --dry-run) DRY=1 ;;
    --yes|-y) YES=1 ;;
    -*) die "unknown option '$1' (see --help)" 2 ;;
    *) if [ -z "$CMD" ]; then CMD="$1"; elif [ -z "$TARGET" ]; then TARGET="$1"; else die "unexpected argument '$1'" 2; fi ;;
  esac
  shift
done

validate_port() {
  local val="$1" flag="$2" min="$3" max="$4"
  case "$val" in ''|*[!0-9]*|0*) die "$flag needs an integer without leading zeros ($min..$max)" 2 ;; esac
  if [ "$val" -lt "$min" ] || [ "$val" -gt "$max" ]; then
    die "$flag must be in $min..$max, got $val" 2
  fi
}

validate_port "$PORT" "--port" 1 65535
validate_port "$ALS_PORT" "--als-port" 8011 8029
validate_port "$ANIMLOCO_PORT" "--animloco-port" 8011 8029
if [[ ! "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  die "--version needs x.y.z, not '$VERSION'" 2
fi
case "$UE_OVERRIDE" in ''|5.[0-9]|5.[0-9][0-9]) ;; *) die "--ue needs 5.N (e.g. 5.8), not '$UE_OVERRIDE'" 2 ;; esac
case "$FORMAT" in yaml|json) ;; *) die "--format must be 'yaml' or 'json', not '$FORMAT'" 2 ;; esac
if [ "$HOST_DIR_SET" -eq 1 ]; then
  [ -n "$HOST_DIR" ] || die "--host-dir needs a path" 2
else
  HOST_DIR="$PROJECT_CWD/.studio-mcp/unreal-mcp"
fi

# ── helpers ────────────────────────────────────────────────────────────────────

is_windows() { case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) return 0 ;; *) return 1 ;; esac; }

# A path a native Windows program understands (C:/x/y); unchanged elsewhere.
native_path() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }

have_node() { command -v node >/dev/null 2>&1; }
json() { node "$(native_path "$JSONTOOL")" "$@"; }

find_python() {
  local cand
  for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import sys" >/dev/null 2>&1; then
      printf '%s' "$cand"
      return 0
    fi
  done
  return 1
}

# Ask before a write. --dry-run never writes, so it never asks.
confirm() {
  [ "$DRY" -eq 1 ] && return 0
  [ "$YES" -eq 1 ] && return 0
  if [ ! -t 0 ]; then
    say "   (no terminal to ask on — re-run with --yes once the change above is approved)"
    return 1
  fi
  local a; read -r -p "   $1 [y/N] " a
  case "$a" in y|Y|yes|YES) return 0 ;; *) return 1 ;; esac
}

UPROJECT="" PROJDIR=""
_glob_uprojects() {
  local dir="$1" f
  UPROJECT_LIST=()
  for f in "$dir"/*.uproject; do
    [ -f "$f" ] && UPROJECT_LIST+=("$f")
  done
}

resolve_project() {
  local UPROJECT_LIST=()
  if [ -n "$PROJECT" ]; then
    if [ -d "$PROJECT" ]; then
      _glob_uprojects "$PROJECT"
      [ "${#UPROJECT_LIST[@]}" -eq 1 ] || die "need exactly one .uproject in $PROJECT"
      PROJECT="${UPROJECT_LIST[0]}"
    fi
    case "$PROJECT" in *.uproject) ;; *) die "--project must name a .uproject or its folder" 2 ;; esac
    [ -f "$PROJECT" ] || die "$PROJECT does not exist"
    UPROJECT="$(cd "$(dirname "$PROJECT")" && pwd)/$(basename "$PROJECT")"
  else
    _glob_uprojects "$PROJECT_CWD"
    [ "${#UPROJECT_LIST[@]}" -eq 0 ] && return 1
    [ "${#UPROJECT_LIST[@]}" -gt 1 ] && die "several .uproject files in $PROJECT_CWD — pick one with --project" 2
    UPROJECT="$(cd "$(dirname "${UPROJECT_LIST[0]}")" && pwd)/$(basename "${UPROJECT_LIST[0]}")"
  fi
  PROJDIR="$(dirname "$UPROJECT")"
  if [ "$HOST_DIR_SET" -eq 0 ]; then
    HOST_DIR="$PROJDIR/.studio-mcp/unreal-mcp"
  fi
  return 0
}
require_project() {
  resolve_project && return 0
  die "no .uproject in $PROJECT_CWD. Create the Unreal project first (/setup-engine), or pass --project <path>."
}
require_node() { have_node || die "Node.js not found — install Node 20+ (https://nodejs.org) and re-run."; }

editor_running() {
  if is_windows; then tasklist 2>/dev/null | grep -qi '^UnrealEditor'
  else pgrep -f '^([^[:space:]]*/)?UnrealEditor(-[A-Za-z0-9_.-]+)?([[:space:]]|$)' >/dev/null 2>&1; fi
}

editor_config_dir() {
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) printf 'WindowsEditor' ;;
    Darwin) printf 'MacEditor' ;;
    *) printf 'LinuxEditor' ;;
  esac
}
user_ini() { printf '%s/Saved/Config/%s/EditorPerProjectUserSettings.ini' "$PROJDIR" "$(editor_config_dir)"; }

ini_get() {
  awk -v sec="$2" -v key="$3" '
    { line = $0; sub(/\r$/, "", line) }
    line ~ /^\[.*\]$/ { insec = (line == sec); next }
    insec && index(line, key "=") == 1 { print substr(line, length(key) + 2); exit }
  ' "$1" 2>/dev/null
}

# Set key=value inside [section]: replace the key, add it to the section, or append
# the section. Keeps CRLF files CRLF.
ini_set() {
  local f="$1" sec="$2" key="$3" val="$4" tmp
  mkdir -p "$(dirname "$f")" && touch "$f" || return 1
  tmp="$f.setup-mcp.$$"
  awk -v sec="$sec" -v key="$key" -v val="$val" '
    {
      line = $0; cr = ""
      if (sub(/\r$/, "", line)) { cr = "\r"; crlf = "\r" }
      if (line ~ /^\[.*\]$/) {
        if (insec && !done) { print key "=" val cr; done = 1 }
        printf "%s", held; held = ""
        insec = (line == sec); if (insec) seen = 1
        print $0; next
      }
      if (insec && line == "") { held = held $0 "\n"; next }
      printf "%s", held; held = ""
      if (insec && index(line, key "=") == 1) { if (!done) { print key "=" val cr; done = 1 }; next }
      print $0
    }
    END {
      if (insec && !done) { print key "=" val crlf; done = 1 }
      printf "%s", held
      if (!seen) { if (NR > 0) print crlf; print sec crlf; print key "=" val crlf }
    }' "$f" > "$tmp" && mv "$tmp" "$f"
}

# `disable:` inline ([a, feedback]) or as a block list (- feedback).
feedback_off() {
  awk '
    /^[[:space:]]*disable:/ { inlist = 1; if ($0 ~ /[^A-Za-z_]feedback([^A-Za-z_]|$)/) found = 1; next }
    inlist && /^[[:space:]]*-[[:space:]]*feedback[[:space:]]*$/ { found = 1; next }
    inlist && !/^[[:space:]]*-/ { inlist = 0 }
    END { exit found ? 0 : 1 }
  ' "$1" 2>/dev/null
}

mcp_entry() { [ -f "$MCPJSON" ] && have_node && json mcp-list "$(native_path "$MCPJSON")" 2>/dev/null | awk -F'\t' -v n="$1" '$1 == n { print $2 }'; }

# Stop before planning anything when the DSH installer state JSON exists but cannot be read.
require_readable_mcpjson() {
  [ -f "$MCPJSON" ] || return 0
  json mcp-list "$(native_path "$MCPJSON")" >/dev/null || die "fix or move $(native_path "$MCPJSON") (not valid JSON), then re-run"
}

# Result lines from mcp-json.mjs ("name<TAB>state") as "   name — state".
show() { awk -F'\t' '{ print "   " $1 " — " $2 }'; }

# ── dsh-config ─────────────────────────────────────────────────────────────────

cmd_dsh_config() {
  require_node
  local args=(--format "$FORMAT" --state "$(native_path "$MCPJSON")" --pin-file "$(native_path "$ENGINE_PIN")" --ue-mcp-version "$VERSION")
  [ -n "$PROJECT" ] && args+=(--project "$(native_path "$PROJECT")")
  [ "$CHANNELS_SET" -eq 1 ] && args+=(--channels "$CHANNELS")
  [ "$PROXY" -eq 1 ] && args+=(--proxy)
  [ "$PORT_SET" -eq 1 ] && args+=(--port "$PORT")
  [ "$ALS_PORT_SET" -eq 1 ] && args+=(--als-port "$ALS_PORT")
  [ "$ANIMLOCO_PORT_SET" -eq 1 ] && args+=(--animloco-port "$ANIMLOCO_PORT")
  [ "$HOST_DIR_SET" -eq 1 ] && args+=(--host-dir "$(native_path "$HOST_DIR")")
  [ -n "$ENGINE" ] && args+=(--engine "$(native_path "$ENGINE")")
  node "$(native_path "$DSHCONFIGTOOL")" "${args[@]}"
  exit $?
}

# ── status ─────────────────────────────────────────────────────────────────────

cmd_status() {
  say "Unreal MCP — status (read-only)"
  say "  studio root: $ROOT"
  if resolve_project; then say "  project:     $UPROJECT"
  else say "  project:     no .uproject in $PROJECT_CWD — create the Unreal project first (/setup-engine) or pass --project"; fi
  if have_node; then say "  node:        $(node --version)$(command -v npx >/dev/null 2>&1 && printf ', npx available')"
  else say "  node:        not found (needed for JSON edits, dsh-config, and ue-mcp)"; fi

  if [ ! -f "$MCPJSON" ]; then say "  state:       none at $(native_path "$MCPJSON") (no installer bookkeeping yet)"
  elif have_node; then
    local lines; lines=$(json mcp-list "$(native_path "$MCPJSON")")
    if [ -z "$lines" ]; then say "  state:       $(native_path "$MCPJSON") (no servers recorded)"
    else
      say "  state:       $(native_path "$MCPJSON")"
      printf '%s\n' "$lines" | while IFS="$(printf '\t')" read -r n s; do say "    - $n → $s"; done
    fi
  else say "  state:       $(native_path "$MCPJSON") (node needed to read it)"; fi

  if [ -n "$UPROJECT" ]; then
    if have_node; then
      json uproject-status "$(native_path "$UPROJECT")" ModelContextProtocol AllToolsets UE_MCP_Bridge VibeUE BlueprintDumpTool UnrealMCP AnimLoco \
        | while IFS="$(printf '\t')" read -r n s; do say "  plugin:      $n — $s"; done
    fi
    local ini; ini=$(user_ini)
    local now; now=$(ini_get "$ini" "$EPIC_SECTION" bAutoStartServer); say "  auto-start:  bAutoStartServer=${now:-unset}$( [ -f "$ini" ] || printf ' (no per-user editor config yet)')"
    if [ -f "$PROJDIR/ue-mcp.yml" ]; then
      if feedback_off "$PROJDIR/ue-mcp.yml"; then say "  ue-mcp.yml:  present, feedback disabled"
      else say "  ue-mcp.yml:  present, feedback NOT disabled — add 'feedback' to ue-mcp.disable (coordination rule 7)"; fi
    else say "  ue-mcp.yml:  none"; fi
    [ -d "$PROJDIR/Plugins/UE_MCP_Bridge" ] && say "  bridge:      Plugins/UE_MCP_Bridge present" || say "  bridge:      Plugins/UE_MCP_Bridge absent"
    if [ -d "$PROJDIR/Plugins/VibeUE" ]; then
      if diff -rq "$VIBEUE_SRC" "$PROJDIR/Plugins/VibeUE" >/dev/null 2>&1; then say "  vibeue:      Plugins/VibeUE present, same as tools/unreal-plugins/VibeUE"
      else say "  vibeue:      Plugins/VibeUE present, DIFFERS from tools/unreal-plugins/VibeUE"; fi
    else say "  vibeue:      Plugins/VibeUE absent (studio copy: tools/unreal-plugins/VibeUE)"; fi
    if [ -d "$PROJDIR/Plugins/BlueprintDumpTool" ]; then
      if same_tree "$BPDUMP_SRC" "$PROJDIR/Plugins/BlueprintDumpTool"; then say "  bp-dump:     Plugins/BlueprintDumpTool present, same as tools/unreal-plugins/BlueprintDumpTool"
      else say "  bp-dump:     Plugins/BlueprintDumpTool present, DIFFERS from tools/unreal-plugins/BlueprintDumpTool"; fi
    else say "  bp-dump:     Plugins/BlueprintDumpTool absent"; fi
    [ -d "$PROJDIR/Plugins/UnrealMCP" ] && say "  anim-dump:   Plugins/UnrealMCP present" || say "  anim-dump:   Plugins/UnrealMCP absent"
    if [ -d "$PROJDIR/Plugins/AnimLoco" ]; then
      if same_tree "$ANIMLOCO_SRC" "$PROJDIR/Plugins/AnimLoco"; then say "  animloco:    Plugins/AnimLoco present, same as tools/unreal-plugins/AnimLoco"
      else say "  animloco:    Plugins/AnimLoco present, DIFFERS from tools/unreal-plugins/AnimLoco"; fi
    else say "  animloco:    Plugins/AnimLoco absent"; fi
  fi
  say "  host clone:  $(host_state)"
  say "  engine:      $( m=$(resolve_minor 2>/dev/null); [ -n "$m" ] && printf 'UE 5.%s → install would set up: %s' "$m" "$(default_channels "$m" | tr ' ' ',')" || printf 'unknown (EngineAssociation not 5.x) — install needs --ue 5.N')"
  say "  dsh config:  predeclared rows in cordis.patch.yml (unreal-mcp:8000, animloco:8017, als-agent-bridge:8012)"
  say "               stdio/custom snippet: bash \"\$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh\" dsh-config --format yaml"
  local s stray=""; for s in $UEMCP_SKILLS; do [ -d "$ROOT/skills/$s" ] && stray="$stray $s"; done
  [ -n "$stray" ] && say "  leftover:    ue-mcp skill copies in skills/:$stray (re-run init with --no-skills, delete the copies)"
  if [ -n "$PROJDIR" ] && command -v git >/dev/null 2>&1 && git -C "$PROJDIR" rev-parse >/dev/null 2>&1; then
    local g; g=$(git -C "$PROJDIR" status --porcelain -- ue-mcp.yml Plugins/UE_MCP_Bridge Plugins/VibeUE Plugins/BlueprintDumpTool Plugins/UnrealMCP Plugins/AnimLoco '*.uproject' 2>/dev/null)
    [ -n "$g" ] && { say "  git:         MCP-related changes in $PROJDIR:"; printf '%s\n' "$g" | sed 's/^/                 /'; }
  fi
  return 0
}

# ── epic ───────────────────────────────────────────────────────────────────────

cmd_epic() {
  require_project; require_node; require_readable_mcpjson
  say "Epic's official MCP server for $(basename "$UPROJECT") (UE 5.8+, Experimental)."
  [ "$DRY" -eq 1 ] && say "(dry run — nothing will be written)"
  if editor_running; then
    say "WARNING: an Unreal Editor is running. It rewrites its per-user config on exit and only"
    say "         loads plugin changes on restart — close it first if this is the project."
    confirm "Continue anyway?" || die "stopped: close the editor and re-run"
  fi
  local uemcp; uemcp=$(mcp_entry ue-mcp)
  if [ -n "$uemcp" ]; then
    say "NOTE: installer state already records ue-mcp ($uemcp). One server per project is the default"
    say "      (skills/ue5-mcp/references/ue-mcp-server.md §1); with both, route each task per §0b."
    confirm "Record Epic's server beside it?" || die "stopped: kept ue-mcp only"
  fi

  step "1/3 Plugins in $(basename "$UPROJECT"): ModelContextProtocol + AllToolsets"
  local plan
  if ! plan=$(json uproject-enable "$(native_path "$UPROJECT")" ModelContextProtocol AllToolsets --dry-run); then
    bad "could not read $(basename "$UPROJECT") as JSON"
  else
    printf '%s\n' "$plan" | show
  fi
  if [ -n "$plan" ] && printf '%s\n' "$plan" | grep -qv 'unchanged$'; then
    if confirm "Write these plugin entries to $(basename "$UPROJECT")?"; then
      [ "$DRY" -eq 1 ] || { json uproject-enable "$(native_path "$UPROJECT")" ModelContextProtocol AllToolsets >/dev/null && changed "$(basename "$UPROJECT")" || bad "could not write $UPROJECT"; }
    else skip "plugins not enabled — the server never starts without them"; fi
  fi

  step "2/3 Auto-start in the per-user editor config"
  local ini; ini=$(user_ini)
  say "   ${ini#$PROJDIR/}  $EPIC_SECTION"
  local now; now=$(ini_get "$ini" "$EPIC_SECTION" bAutoStartServer); say "   bAutoStartServer=True (now: ${now:-unset})"
  [ "$PORT" != 8000 ] && say "   ServerPortNumber=$PORT"
  if [ "$(ini_get "$ini" "$EPIC_SECTION" bAutoStartServer)" = "True" ] && { [ "$PORT" = 8000 ] || [ "$(ini_get "$ini" "$EPIC_SECTION" ServerPortNumber)" = "$PORT" ]; }; then
    say "   unchanged"
  elif confirm "Write the auto-start setting (per-user, under Saved/ — not committed)?"; then
    if [ "$DRY" -eq 0 ]; then
      ini_set "$ini" "$EPIC_SECTION" bAutoStartServer True || bad "could not write $ini"
      [ "$PORT" != 8000 ] && { ini_set "$ini" "$EPIC_SECTION" ServerPortNumber "$PORT" || bad "could not write $ini"; }
      changed "${ini#$PROJDIR/}"
    fi
  else skip "auto-start off — run ModelContextProtocol.StartServer in the editor console each session"; fi

  step "3/3 DSH installer state ($(native_path "$MCPJSON"))"
  if [ -n "$(mcp_entry unreal-mcp-proxy)" ]; then
    say "   unreal-mcp-proxy is recorded — leaving it (never configure the proxy and a direct entry together)"
  else
    local entry="{\"type\":\"http\",\"url\":\"http://127.0.0.1:$PORT/mcp\"}" mplan
    if ! mplan=$(json mcp-set "$(native_path "$MCPJSON")" unreal-mcp "$entry" --dry-run); then
      bad "could not read installer state JSON — fix or move it, then re-run"
    elif [ "$(printf "%s" "$mplan" | cut -f2)" = "unchanged" ]; then say "   unreal-mcp unchanged → http://127.0.0.1:$PORT/mcp"
    elif say "   unreal-mcp $(printf "%s" "$mplan" | cut -f2) → http://127.0.0.1:$PORT/mcp"; confirm "Record unreal-mcp in DSH installer state ($(native_path "$MCPJSON"))?"; then
      [ "$DRY" -eq 1 ] || { json mcp-set "$(native_path "$MCPJSON")" unreal-mcp "$entry" >/dev/null && changed "installer-state" || bad "could not write $MCPJSON"; }
    else skip "unreal-mcp not recorded in installer state"; fi
  fi

  if [ "$PROXY" -eq 1 ]; then
    step "Optional: Epic's stdio proxy"
    epic_proxy
  fi

  finish "Next: start the editor (Output Log shows the MCP server starting), then enable the
      ue-studio-mcp-unreal row in DSH Plugins (default port 8000), or emit custom port/proxy config with:
      bash \"\$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh\" dsh-config --format yaml --channels epic$( [ "$PORT" != 8000 ] && printf ' --port %s' "$PORT" )$( [ "$PROXY" -eq 1 ] && { [ -n "$ENGINE" ] && printf ' --proxy --engine "%s"' "$(native_path "$ENGINE")" || printf ' --proxy --engine "<UE root>"'; } )
      Verify with one read-only call (list_toolsets). Contract: /ue5-mcp §0."
}

epic_proxy() {
  local eng="$ENGINE" pin="$ENGINE_PIN" plat exe
  [ -z "$eng" ] && [ -f "$pin" ] && eng=$(grep -v '^[[:space:]]*#' "$pin" | grep -m1 . | tr -d '\r')
  [ -z "$eng" ] && { skip "proxy: no engine root — pass --engine <root> (or pin one with /learn-engine-api doctor)"; return; }
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) plat="Win64"; exe="unreal_mcp_proxy.exe" ;;
    Darwin) plat="Mac"; exe="unreal_mcp_proxy" ;;
    *) case "$(uname -m)" in aarch64|arm64) plat="LinuxArm64" ;; *) plat="Linux" ;; esac; exe="unreal_mcp_proxy" ;;
  esac
  [ -d "$eng/Engine" ] || { [ -d "$eng/../Engine" ] && eng="$eng/.."; }
  local bin="$eng/Engine/Plugins/Experimental/ModelContextProtocol/Extras/Proxy/Bin/$plat/$exe"
  if [ ! -f "$bin" ]; then skip "proxy: $bin not found — this engine ships no proxy; keep the direct HTTP entry"; return; fi
  say "   $bin --mcp-json $(native_path "$MCPJSON") install"
  if confirm "Install the proxy entry into DSH installer state (replaces the HTTP entry with unreal-mcp-proxy)?"; then
    [ "$DRY" -eq 1 ] || { mkdir -p "$(dirname "$MCPJSON")" && "$bin" --mcp-json "$(native_path "$MCPJSON")" install && changed "installer-state(proxy)" || bad "proxy install failed"; }
  else skip "proxy not installed"; fi
}

# ── ue-mcp ─────────────────────────────────────────────────────────────────────

cmd_uemcp() {
  require_project; require_node; require_readable_mcpjson
  command -v npx >/dev/null 2>&1 || die "npx not found — it ships with Node.js 20+."
  say "ue-mcp $VERSION for $(basename "$UPROJECT") (UE 5.4–5.8; bridge plugin compiles in the editor)."
  [ "$DRY" -eq 1 ] && say "(dry run — remote npx is not executed and nothing will be written)"
  if editor_running; then
    say "WARNING: an Unreal Editor is running. ue-mcp asks for it to be closed during init."
    confirm "Continue anyway?" || die "stopped: close the editor and re-run"
  fi
  if [ -n "$(mcp_entry unreal-mcp)$(mcp_entry unreal-mcp-proxy)" ]; then
    say "NOTE: Epic's server is already recorded in installer state. One server per project is the default;"
    say "      on 5.8 ue-mcp already carries Epic's tools as epic_* actions (/ue5-mcp §0b)."
    confirm "Add ue-mcp beside it?" || die "stopped: kept Epic's server only"
  fi

  step "1/3 ue-mcp.yml (studio template: feedback off, checkpoints on)"
  if [ -f "$PROJDIR/ue-mcp.yml" ]; then
    say "   present — kept as it is"
    feedback_off "$PROJDIR/ue-mcp.yml" || say "   WARNING: it does not disable 'feedback' — add it to ue-mcp.disable (coordination rule 7)"
  elif [ ! -f "$TEMPLATE" ]; then bad "template missing: ${TEMPLATE#$ROOT/}"
  elif confirm "Copy ${TEMPLATE#$ROOT/} to $(native_path "$PROJDIR")/ue-mcp.yml?"; then
    [ "$DRY" -eq 1 ] || { cp "$TEMPLATE" "$PROJDIR/ue-mcp.yml" && changed "ue-mcp.yml" || bad "could not copy the template"; }
  else skip "no ue-mcp.yml — init will create upstream defaults (feedback tool not disabled)"; fi

  step "2/3 ue-mcp init (bridge plugin, .uproject plugins, client entry imported to DSH state)"
  # External ue-mcp CLI requires --clients=claude-code to emit the project-scoped server entry;
  # we immediately import that entry into DSH installer state and delete any transient file it created.
  local had_transient=0
  local transient_cfg="$PROJDIR/.mcp.json"
  [ -f "$transient_cfg" ] && had_transient=1
  _UEMCP_TRANSIENT_CLEANUP=""
  if [ "$DRY" -eq 0 ] && [ "$had_transient" -eq 0 ]; then
    _UEMCP_TRANSIENT_CLEANUP="$transient_cfg"
    trap '[ -n "${_UEMCP_TRANSIENT_CLEANUP:-}" ] && rm -f "$_UEMCP_TRANSIENT_CLEANUP"' EXIT
    trap '[ -n "${_UEMCP_TRANSIENT_CLEANUP:-}" ] && rm -f "$_UEMCP_TRANSIENT_CLEANUP"; exit 130' INT
    trap '[ -n "${_UEMCP_TRANSIENT_CLEANUP:-}" ] && rm -f "$_UEMCP_TRANSIENT_CLEANUP"; exit 143' TERM
  fi
  local args=(-y --min-release-age=0 "ue-mcp@$VERSION" init --yes "--project=$(native_path "$UPROJECT")"
              --clients=claude-code --pin --no-feedback --no-hook --no-skills)
  [ "$DRY" -eq 1 ] && args+=(--dry-run)
  say "   (cd $(native_path "$PROJDIR") && npx ${args[*]})"
  say "   It deploys Plugins/UE_MCP_Bridge/, enables UE_MCP_Bridge, PythonScriptPlugin and the"
  say "   category plugins in the .uproject, and produces the ue-mcp stdio command imported into DSH state."
  if [ "$DRY" -eq 1 ]; then
    say "   (dry run) would invoke npx above (skipped offline)"
  elif confirm "Run it?"; then
    if (cd "$PROJDIR" && npx "${args[@]}"); then
      changed "ue-mcp-init"
    else
      bad "ue-mcp init failed — see its output above; npx ue-mcp doctor diagnoses most setups"
    fi
  else skip "init not run — nothing installed"; fi

  step "3/3 Import entry into DSH installer state and verify"
  if [ "$DRY" -eq 1 ]; then say "   dry run — nothing to check"
  else
    if [ -f "$transient_cfg" ]; then
      local raw_entry
      if raw_entry=$(json mcp-get "$(native_path "$transient_cfg")" ue-mcp 2>/dev/null); then
        json mcp-set "$(native_path "$MCPJSON")" ue-mcp "$raw_entry" >/dev/null && changed "installer-state" || bad "could not write $MCPJSON"
      fi
      if [ "$had_transient" -eq 0 ]; then
        rm -f "$transient_cfg"
      fi
    fi
    _UEMCP_TRANSIENT_CLEANUP=""
    trap - EXIT INT TERM
    local pinned; pinned=$(mcp_entry ue-mcp)
    if [ -z "$pinned" ]; then bad "no ue-mcp entry recorded in installer state ($MCPJSON)"
    else case "$pinned" in *"ue-mcp@$VERSION"*) say "   state → $pinned" ;; *) say "   WARNING: entry not pinned to $VERSION: $pinned" ;; esac; fi
    feedback_off "$PROJDIR/ue-mcp.yml" && say "   ue-mcp.yml: feedback disabled" || bad "ue-mcp.yml does not disable 'feedback' — add it to ue-mcp.disable"
    local s; for s in $UEMCP_SKILLS; do [ -d "$ROOT/skills/$s" ] && bad "skill copy skills/$s — delete it (merged into the studio skills)"; done
  fi

  finish "Next: open the editor once so the bridge compiles and loads, then generate DSH stdio config:
      bash \"\$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh\" dsh-config --format yaml --channels ue-mcp --project \"$(native_path "$UPROJECT")\"
      Add that entry in DSH MCP settings / cordis.patch.yml, enable it, and call project(get_status). Contract: /ue5-mcp §0b."
}

# ── vibeue ─────────────────────────────────────────────────────────────────────

# Engine minor from the .uproject's EngineAssociation ("5.8"); empty for a GUID (source build).
engine_minor() {
  node -e 'try{const t=require("fs").readFileSync(process.argv[1],"utf8").replace(/^\uFEFF/,"");const a=String(JSON.parse(t).EngineAssociation||"");const m=a.match(/^5\.(\d+)/);process.stdout.write(m?m[1]:"")}catch(e){}' "$(native_path "$UPROJECT")"
}

cmd_vibeue() {
  require_project; require_node
  [ -f "$VIBEUE_SRC/VibeUE.uplugin" ] || die "the studio copy is missing: $VIBEUE_SRC/VibeUE.uplugin"
  say "VibeUE for $(basename "$UPROJECT") — expands Epic's MCP server (UE 5.8+). Guide: /ue5-mcp references/vibeue.md"
  [ "$DRY" -eq 1 ] && say "(dry run — nothing will be written)"
  local minor; minor=$(engine_minor)
  if [ -n "$minor" ] && [ "$minor" -lt 8 ]; then
    die "the .uproject targets UE 5.$minor; VibeUE needs Epic's ModelContextProtocol + ToolsetRegistry (5.8+). Not installed."
  fi
  [ -z "$minor" ] && say "NOTE: EngineAssociation is not a 5.x version (source build?) — VibeUE needs 5.8+; check the engine before building."
  local mcp; mcp=$(json uproject-status "$(native_path "$UPROJECT")" ModelContextProtocol | cut -f2)
  if [ "$mcp" != "enabled" ]; then
    planned epic || die "Epic's ModelContextProtocol is not enabled in $(basename "$UPROJECT") — run 'setup-mcp.sh epic' first."
    say "NOTE: ModelContextProtocol is not enabled yet — the epic step earlier in this dry run would enable it."
  fi
  if editor_running; then
    say "WARNING: an Unreal Editor is running; it loads a new plugin only after a rebuild and restart."
    confirm "Continue anyway?" || die "stopped: close the editor and re-run"
  fi

  step "1/2 Copy tools/unreal-plugins/VibeUE → Plugins/VibeUE"
  local dest="$PROJDIR/Plugins/VibeUE"
  if [ -d "$dest" ]; then
    if diff -rq "$VIBEUE_SRC" "$dest" >/dev/null 2>&1; then say "   unchanged (same files as the studio copy)"
    else skip "Plugins/VibeUE exists and differs from the studio copy — move it aside, then re-run"; fi
  elif confirm "Copy the plugin ($(du -sh "$VIBEUE_SRC" 2>/dev/null | cut -f1)) into ${dest#$PROJDIR/}?"; then
    if [ "$DRY" -eq 0 ]; then
      mkdir -p "$PROJDIR/Plugins" && cp -R "$VIBEUE_SRC" "$dest" && changed "${dest#$PROJDIR/}" || bad "could not copy into $dest"
    fi
  else skip "plugin not copied — nothing for the editor to load"; fi

  step "2/2 Enable VibeUE in $(basename "$UPROJECT")"
  local plan
  if ! plan=$(json uproject-enable "$(native_path "$UPROJECT")" VibeUE --dry-run); then bad "could not read $(basename "$UPROJECT") as JSON"
  else printf '%s\n' "$plan" | show; fi
  if [ -n "$plan" ] && printf '%s\n' "$plan" | grep -qv 'unchanged$'; then
    if confirm "Write the VibeUE plugin entry to $(basename "$UPROJECT")?"; then
      [ "$DRY" -eq 1 ] || { json uproject-enable "$(native_path "$UPROJECT")" VibeUE >/dev/null && changed "$(basename "$UPROJECT")" || bad "could not write $UPROJECT"; }
    else skip "VibeUE not enabled in the .uproject"; fi
  fi

  finish "Next: build the editor target (/ue-build) and restart the editor; list_toolsets then shows the
      *Service toolsets and ListSkills VibeUE's skills. WARNING: do NOT run VibeUE.GenerateAgentConfig
      (it writes into the project's legacy CLAUDE.md, whereas DSH uses AGENTS.md).
      Network tools (deep_research, terrain_data, Fab) run only on explicit user request.
      Plugins/VibeUE is a copy: commit it only if the team should carry it in the project."
}

# ── shared by blueprint-dump, anim-dump, animloco, install ────────────────────

# Same files, ignoring what the editor build adds inside a plugin folder.
same_tree() { diff -rq -x Binaries -x Intermediate "$1" "$2" >/dev/null 2>&1; }

# Was <channel> scheduled earlier in this install run? (A dry run never writes, so later
# channels check their prerequisites against the plan instead of the files.)
planned() { [ "$DRY" -eq 1 ] && case " $PLANNED " in *" $1 "*) return 0 ;; esac; return 1; }

# Engine minor: --ue wins, else the .uproject's EngineAssociation; empty when unknown.
resolve_minor() {
  if [ -n "$UE_OVERRIDE" ]; then printf '%s' "${UE_OVERRIDE#5.}"; return; fi
  [ -n "$UPROJECT" ] && have_node && engine_minor
}

# The per-version set `install` picks (anim-dump only on request: it needs a C++ build gate).
default_channels() {
  local m="$1" set=""
  if [ "$m" -ge 8 ]; then set="epic vibeue blueprint-dump animloco"
  elif [ "$m" -ge 4 ]; then set="ue-mcp blueprint-dump"; fi
  [ -n "$set" ] && [ "$WITH_ANIM" -eq 1 ] && set="$set anim-dump"
  printf '%s' "$set"
}

# ── animloco ──────────────────────────────────────────────────────────────────

cmd_animloco() {
  require_project; require_node
  local port="$ANIMLOCO_PORT"
  if [ "$CMD" = "animloco" ] && [ "$PORT_SET" -eq 1 ] && [ "$ANIMLOCO_PORT_SET" -eq 0 ]; then
    validate_port "$PORT" "--port" 8011 8029
    port="$PORT"
  fi
  [ -f "$ANIMLOCO_SRC/AnimLoco.uplugin" ] || die "the studio copy is missing: $ANIMLOCO_SRC/AnimLoco.uplugin"
  [ -f "$ANIMLOCO_SYNC" ] || die "the AnimLoco sync helper is missing: $ANIMLOCO_SYNC"
  say "AnimLoco for $(basename "$UPROJECT") — $( [ "$ANIMLOCO_MODE" = copy ] && printf 'physical copy' || printf 'NTFS junction' ) (port $port)."
  say "Source: $(native_path "$ANIMLOCO_SRC")"
  [ "$DRY" -eq 1 ] && say "(dry run — nothing will be written)"
  local dest="$PROJDIR/Plugins/AnimLoco"
  step "1/2 Deploy tools/unreal-plugins/AnimLoco → Plugins/AnimLoco"
  if [ "$ANIMLOCO_MODE" = "copy" ] && [ -d "$dest" ] && same_tree "$ANIMLOCO_SRC" "$dest"; then
    say "   unchanged (same files as the studio copy)"
  elif [ "$DRY" -eq 0 ]; then
    local pybin
    if ! pybin=$(find_python); then
      bad "python3/python not found — needed to run sync_animloco_plugin.py"
    else
      local sync_args=(--hosts "$(native_path "$PROJDIR")" --plugins AnimLoco)
      if [ "$ANIMLOCO_MODE" = "copy" ]; then sync_args+=(--copy); else sync_args+=(--junction); fi
      if confirm "Deploy AnimLoco into ${dest#$PROJDIR/}?"; then
        "$pybin" "$(native_path "$ANIMLOCO_SYNC")" "${sync_args[@]}" && changed "${dest#$PROJDIR/}" || bad "AnimLoco deployment failed"
      else skip "AnimLoco was not deployed"; fi
    fi
  else
    say "   would deploy $( [ "$ANIMLOCO_MODE" = copy ] && printf 'a copy' || printf 'a junction' ) at Plugins/AnimLoco"
  fi
  step "2/2 Enable AnimLoco in $(basename "$UPROJECT")"
  enable_plugins AnimLoco
  finish "Next: enable the ue-studio-mcp-animloco row in DSH Plugins (default port 8017), or emit custom port config with:
      bash \"\$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh\" dsh-config --format yaml --channels animloco --animloco-port $port
      AnimLoco requires an isolated port in 8011..8029 (never 8000)."
}

host_state() {
  if [ ! -d "$HOST_DIR/.git" ]; then printf 'none at %s' "$(native_path "$HOST_DIR")"; return; fi
  local head; head=$(git -C "$HOST_DIR" rev-parse HEAD 2>/dev/null)
  local patched="unpatched"; grep -q 'studio:anim-dump' "$HOST_DIR/Python/unreal_mcp_server.py" 2>/dev/null && patched="patched"
  if [ "$head" = "$HOST_SHA" ]; then printf '%s at the pinned commit %s, %s' "$(native_path "$HOST_DIR")" "${HOST_SHA:0:7}" "$patched"
  else printf '%s at %s — NOT the pinned %s' "$(native_path "$HOST_DIR")" "${head:0:7}" "${HOST_SHA:0:7}"; fi
}

# Copy a studio plugin folder into <project>/Plugins/<name>, never over a differing copy.
copy_plugin() {
  local src="$1" name="$2" dest="$PROJDIR/Plugins/$2"
  if [ -d "$dest" ]; then
    if same_tree "$src" "$dest"; then say "   unchanged (same files as $(native_path "$src"))"
    else skip "Plugins/$name exists and differs from $(native_path "$src") — move it aside, then re-run"; fi
  elif say "   $(native_path "$src") → ${dest#$PROJDIR/}"; confirm "Copy $name ($(du -sh "$src" 2>/dev/null | cut -f1)) into ${dest#$PROJDIR/}?"; then
    if [ "$DRY" -eq 0 ]; then
      mkdir -p "$PROJDIR/Plugins" && cp -R "$src" "$dest" && changed "${dest#$PROJDIR/}" || bad "could not copy into $dest"
    fi
  else skip "$name not copied — nothing for the editor to load"; fi
}

# Enable plugins in the .uproject, asking first.
enable_plugins() {
  local plan
  if ! plan=$(json uproject-enable "$(native_path "$UPROJECT")" "$@" --dry-run); then bad "could not read $(basename "$UPROJECT") as JSON"; return; fi
  printf '%s\n' "$plan" | show
  if printf '%s\n' "$plan" | grep -qv 'unchanged$'; then
    if confirm "Write these plugin entries to $(basename "$UPROJECT")?"; then
      [ "$DRY" -eq 1 ] || { json uproject-enable "$(native_path "$UPROJECT")" "$@" >/dev/null && changed "$(basename "$UPROJECT")" || bad "could not write $UPROJECT"; }
    else skip "$* not enabled in the .uproject"; fi
  fi
}

# ── blueprint-dump ─────────────────────────────────────────────────────────────

cmd_blueprint_dump() {
  require_project; require_node
  [ -f "$BPDUMP_SRC/BlueprintDumpTool.uplugin" ] || die "the studio copy is missing: $BPDUMP_SRC/BlueprintDumpTool.uplugin"
  say "BlueprintDumpTool for $(basename "$UPROJECT") — DumpAnimBP / DumpBP / DumpBPFolder (UE 5.4–5.8, editor only)."
  say "Guide: /ue5-mcp references/blueprint-distillation.md"
  [ "$DRY" -eq 1 ] && say "(dry run — nothing will be written)"
  local minor; minor=$(resolve_minor)
  [ -n "$minor" ] && [ "$minor" -lt 4 ] && die "the .uproject targets UE 5.$minor; BlueprintDumpTool's version guards start at 5.4. Not installed."
  [ -z "$minor" ] && say "NOTE: engine version unknown (source build?) — BlueprintDumpTool needs 5.4+."
  if editor_running; then
    say "WARNING: an Unreal Editor is running; it loads a new plugin only after a rebuild and restart."
    confirm "Continue anyway?" || die "stopped: close the editor and re-run"
  fi
  step "1/2 Copy tools/unreal-plugins/BlueprintDumpTool → Plugins/BlueprintDumpTool"
  copy_plugin "$BPDUMP_SRC" BlueprintDumpTool
  step "2/2 Enable BlueprintDumpTool in $(basename "$UPROJECT")"
  enable_plugins BlueprintDumpTool
  finish "Next: build the editor target (/ue-build) and restart; in the editor console
      'DumpAnimBP /Game/<path>/<ABP>' writes Saved/AnimBPDumps/<ABP>_Dump.txt. With Epic's server
      on, unreal.SystemLibrary.execute_console_command reaches it too. Read-only: it saves no asset."
}

# ── anim-dump ──────────────────────────────────────────────────────────────────

cmd_anim_dump() {
  require_project; require_node; require_readable_mcpjson
  command -v git >/dev/null 2>&1 || die "git not found — needed to clone $HOST_REPO."
  [ -f "$PATCHER" ] || die "the patcher is missing: $PATCHER"
  say "anim-dump for $(basename "$UPROJECT"): chongdashu/unreal-mcp @ ${HOST_SHA:0:7} + the studio's read-only"
  say "dump_anim_bp / dump_blueprint / dump_chooser_table. Guide: tools/anim-dump/INSTALL.md"
  [ "$DRY" -eq 1 ] && say "(dry run — nothing will be written)"
  local minor; minor=$(resolve_minor) extra=""
  [ -n "$minor" ] && [ "$minor" -lt 4 ] && die "the .uproject targets UE 5.$minor; the extension is written for 5.4–5.8. Not installed."
  [ "$minor" = 4 ] && extra="StructUtils"   # FInstancedStruct before 5.5
  local bp; bp=$(json uproject-status "$(native_path "$UPROJECT")" BlueprintDumpTool | cut -f2)
  if [ "$bp" != "enabled" ]; then
    planned blueprint-dump || die "BlueprintDumpTool is not enabled in $(basename "$UPROJECT") — run 'setup-mcp.sh blueprint-dump' first (dump_anim_bp drives it)."
    say "NOTE: BlueprintDumpTool is not enabled yet — the blueprint-dump step earlier in this dry run would enable it."
  fi
  command -v uv >/dev/null 2>&1 || say "WARNING: uv not found — the anim-dump stdio server runs via uv (https://docs.astral.sh/uv/); install it before enabling in DSH."
  if editor_running; then
    say "WARNING: an Unreal Editor is running; it loads a new plugin only after a rebuild and restart."
    confirm "Continue anyway?" || die "stopped: close the editor and re-run"
  fi

  step "1/4 Host clone: $HOST_REPO @ ${HOST_SHA:0:7} → $(native_path "$HOST_DIR")"
  local have_host=0
  if [ -d "$HOST_DIR/.git" ]; then
    if [ "$(git -C "$HOST_DIR" rev-parse HEAD 2>/dev/null)" = "$HOST_SHA" ]; then say "   present at the pinned commit"; have_host=1
    else bad "$(native_path "$HOST_DIR") is a clone at another commit — the patcher's anchors are for ${HOST_SHA:0:7}; move it aside or pass --host-dir"; fi
  elif [ -e "$HOST_DIR" ]; then bad "$(native_path "$HOST_DIR") exists and is not a git clone — move it aside or pass --host-dir"
  elif confirm "Clone $HOST_REPO into $(native_path "$HOST_DIR") (network) and check out ${HOST_SHA:0:7}?"; then
    if [ "$DRY" -eq 1 ]; then say "   (dry run) git clone $HOST_REPO; git checkout --detach $HOST_SHA"
    elif mkdir -p "$(dirname "$HOST_DIR")" && git clone --quiet "$HOST_REPO" "$HOST_DIR" && git -C "$HOST_DIR" -c advice.detachedHead=false checkout --quiet --detach $HOST_SHA; then
      have_host=1; changed "$(native_path "$HOST_DIR")"
    else bad "clone or checkout failed (network, or the pinned commit is gone upstream)"; fi
  else skip "no host clone — nothing to patch or install"; fi

  step "2/4 Apply the extension (tools/anim-dump/patch-host.mjs)"
  if [ "$have_host" -eq 0 ]; then
    [ "$DRY" -eq 1 ] && [ ! -e "$HOST_DIR" ] && say "   (dry run) would patch the bridge, Build.cs and the server, and copy 3 files" \
      || skip "patch: no host clone at the pinned commit"
  else
    local pplan
    if ! pplan=$(node "$(native_path "$PATCHER")" "$(native_path "$HOST_DIR")" --dry-run); then bad "the patcher refused (anchors above) — apply INSTALL.md by hand"
    else
      printf '%s\n' "$pplan" | show
      if printf '%s\n' "$pplan" | grep -qv 'unchanged$'; then
        if confirm "Patch the clone (files under $(native_path "$HOST_DIR"), not the repository)?"; then
          [ "$DRY" -eq 1 ] || { node "$(native_path "$PATCHER")" "$(native_path "$HOST_DIR")" >/dev/null && changed "host-patch" || bad "patching failed"; }
        else skip "clone not patched — the plugin would lack the dump commands"; fi
      fi
    fi
  fi

  step "3/4 Plugin: UnrealMCP → Plugins/UnrealMCP, enabled${extra:+ (+ $extra for UE 5.4)}"
  local ready=0 patched=0
  grep -q 'studio:anim-dump' "$HOST_DIR/Python/unreal_mcp_server.py" 2>/dev/null && patched=1
  if [ "$have_host" -eq 1 ] && { [ "$patched" -eq 1 ] || [ "$DRY" -eq 1 ]; }; then
    copy_plugin "$HOST_DIR/MCPGameProject/Plugins/UnrealMCP" UnrealMCP
    [ -d "$PROJDIR/Plugins/UnrealMCP" ] || [ "$DRY" -eq 1 ] && ready=1
  elif [ "$DRY" -eq 1 ] && [ ! -e "$HOST_DIR" ]; then
    say "   (dry run) would copy the patched plugin into Plugins/UnrealMCP"; ready=1
  else skip "plugin not copied — no patched host clone (steps above)"; fi
  if [ "$ready" -eq 1 ]; then enable_plugins UnrealMCP $extra
  else skip "UnrealMCP not enabled — Plugins/UnrealMCP is not in place"; fi

  step "4/4 DSH installer state ($(native_path "$MCPJSON")): anim-dump"
  if [ "$ready" -eq 0 ]; then
    skip "anim-dump not recorded — the plugin is not in place, so the server would have nothing to talk to"
    finish "Fix the step that failed above and re-run; nothing after it was written."
    return
  fi
  local hp; hp="$(native_path "$HOST_DIR")/Python"
  local entry mplan
  entry=$(node -e 'console.log(JSON.stringify({command:"uv",args:["--directory",process.argv[1],"run","unreal_mcp_server.py"]}))' "$hp")
  if ! mplan=$(json mcp-set "$(native_path "$MCPJSON")" anim-dump "$entry" --dry-run); then bad "could not read installer state JSON"
  elif [ "$(printf '%s' "$mplan" | cut -f2)" = "unchanged" ]; then say "   anim-dump unchanged → uv --directory $hp run unreal_mcp_server.py"
  elif say "   anim-dump $(printf '%s' "$mplan" | cut -f2) → uv --directory $hp run unreal_mcp_server.py"; confirm "Record anim-dump in DSH installer state ($(native_path "$MCPJSON"))?"; then
    [ "$DRY" -eq 1 ] || { json mcp-set "$(native_path "$MCPJSON")" anim-dump "$entry" >/dev/null && changed "installer-state" || bad "could not write $MCPJSON"; }
  else skip "anim-dump not recorded in installer state"; fi

  finish "Next: build the editor target (/ue-build) and restart the editor
      (Output Log shows 'UnrealMCPBridge: Server started on 127.0.0.1:55557'). Generate the DSH stdio entry with:
      bash \"\$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh\" dsh-config --format yaml --channels anim-dump --host-dir \"$(native_path "$HOST_DIR")\"
      Then run tools/anim-dump/INSTALL.md step 6. Until it passes, the channel is UNTESTED.
      The UnrealMCP server has no auth and other commands that mutate: stop it when not in use."
}

# ── install ────────────────────────────────────────────────────────────────────

cmd_install() {
  require_project; require_node
  local -a list=()
  if [ "$CHANNELS_SET" -eq 1 ]; then
    [ -n "$CHANNELS" ] || die "--channels cannot be empty" 2
    local -a raw_list=()
    case "$CHANNELS" in
      *,) die "empty channel entry in --channels '$CHANNELS'" 2 ;;
    esac
    IFS=, read -r -a raw_list <<< "$CHANNELS"
    local tok
    for tok in "${raw_list[@]}"; do
      tok="${tok#"${tok%%[![:space:]]*}"}"
      tok="${tok%"${tok##*[![:space:]]}"}"
      [ -n "$tok" ] || die "empty channel entry in --channels '$CHANNELS'" 2
      list+=("$tok")
    done
    [ "${#list[@]}" -gt 0 ] || die "--channels cannot be empty" 2
  else
    local minor; minor=$(resolve_minor)
    [ -n "$minor" ] || die "NOT DONE: the engine version is unknown (EngineAssociation is not 5.x — a source build?). Re-run with --ue 5.N, or pick channels with --channels."
    local raw_default; raw_default=$(default_channels "$minor")
    [ -n "$raw_default" ] || die "NOT DONE: UE 5.$minor is below every studio channel (5.4+). Nothing installed."
    read -r -a list <<< "$raw_default"
    say "Engine: UE 5.$minor$( [ -n "$UE_OVERRIDE" ] && printf ' (from --ue)' )"
  fi
  local c; for c in "${list[@]}"; do
    case "$c" in epic|ue-mcp|vibeue|blueprint-dump|anim-dump|animloco) ;; *) die "unknown channel '$c' (epic, ue-mcp, vibeue, blueprint-dump, anim-dump, animloco)" 2 ;; esac
  done
  local order_disp=""
  for c in "${list[@]}"; do
    order_disp="${order_disp:+${order_disp} → }$c"
  done
  say "Studio MCP install for $(basename "$UPROJECT"), in this order: $order_disp"
  say "Each step still asks before every write unless --yes; a channel that cannot run says why."
  [ "$DRY" -eq 1 ] && say "(dry run — nothing will be written)"
  confirm "Start?" || die "stopped: nothing installed"

  local results="" rc fn ok=0 n=0 total
  total="${#list[@]}"
  for c in "${list[@]}"; do
    n=$((n + 1))
    printf '\n################ %s (%d/%d) ################\n' "$c" "$n" "$total"
    case "$c" in ue-mcp) fn=cmd_uemcp ;; blueprint-dump) fn=cmd_blueprint_dump ;; anim-dump) fn=cmd_anim_dump ;; *) fn="cmd_$c" ;; esac
    ( SKIPPED=0 FAILED=0 CHANGED=""; "$fn"; [ "$FAILED" -eq 0 ] && [ "$SKIPPED" -eq 0 ] ); rc=$?
    PLANNED="$PLANNED $c"
    if [ "$DRY" -eq 1 ]; then results="$results\n  $c\t$( [ "$rc" -eq 0 ] && printf 'DRY RUN' || printf 'DRY RUN — would not complete (see above)')"
    elif [ "$rc" -eq 0 ]; then results="$results\n  $c\tDONE"; ok=$((ok + 1))
    else results="$results\n  $c\tNOT DONE or PARTLY DONE (see its Result line above)"; fi
  done

  printf '\n################ install summary ################\n'
  printf '%b\n' "$results" | sed '/^$/d' | awk -F'\t' '{ printf "%-18s %s\n", $1, $2 }'
  if [ "$DRY" -eq 1 ]; then say "Result: DRY RUN — nothing was written."
  elif [ "$ok" -eq "$n" ]; then say "Result: DONE — $n channel(s)."
  else say "Result: NOT DONE — $((n - ok)) of $n channel(s) did not complete (named above)."; FAILED=$((n - ok)); fi
  say "Then: build (/ue-build), restart the editor, and enable the matching rows in DSH Plugins.
      For local-path stdio servers or custom ports:
      bash \"\$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh\" dsh-config --format yaml --project \"$(native_path "$UPROJECT")\"
      Channel map: docs/workflow-skill-map.md § MCP channels."
}

# ── remove ─────────────────────────────────────────────────────────────────────

cmd_remove() {
  case "$TARGET" in
    epic)
      require_node; require_readable_mcpjson
      local n; for n in unreal-mcp unreal-mcp-proxy; do
        json mcp-remove "$(native_path "$MCPJSON")" "$n" --dry-run | show
        if json mcp-remove "$(native_path "$MCPJSON")" "$n" --dry-run | grep -q 'removed$' && confirm "Remove $n from DSH installer state?"; then
          [ "$DRY" -eq 1 ] || { json mcp-remove "$(native_path "$MCPJSON")" "$n" >/dev/null && changed "installer-state"; }
        fi
      done
      if resolve_project; then
        local ini; ini=$(user_ini)
        if [ "$(ini_get "$ini" "$EPIC_SECTION" bAutoStartServer)" = "True" ] && confirm "Turn auto-start off in ${ini#$PROJDIR/}?"; then
          [ "$DRY" -eq 1 ] || { ini_set "$ini" "$EPIC_SECTION" bAutoStartServer False && changed "${ini#$PROJDIR/}"; }
        fi
      fi
      finish "ModelContextProtocol and AllToolsets stay enabled in the .uproject; disable them in the
      editor (Edit > Plugins) if the project should not carry them, and disable ue-studio-mcp-unreal in DSH Plugins." ;;
    ue-mcp)
      require_node; require_readable_mcpjson
      json mcp-remove "$(native_path "$MCPJSON")" ue-mcp --dry-run | show
      if json mcp-remove "$(native_path "$MCPJSON")" ue-mcp --dry-run | grep -q 'removed$' && confirm "Remove ue-mcp from DSH installer state?"; then
        [ "$DRY" -eq 1 ] || { json mcp-remove "$(native_path "$MCPJSON")" ue-mcp >/dev/null && changed "installer-state"; }
      fi
      finish "The bridge stays in Plugins/UE_MCP_Bridge and enabled in the .uproject: disable
      UE_MCP_Bridge in the editor (Edit > Plugins), then delete the folder by hand if unwanted.
      Remove any ue-mcp entry you added in DSH MCP settings." ;;
    vibeue)
      require_project; require_node
      json uproject-disable "$(native_path "$UPROJECT")" VibeUE --dry-run | show
      if json uproject-disable "$(native_path "$UPROJECT")" VibeUE --dry-run | grep -q 'disabled$' && confirm "Disable VibeUE in $(basename "$UPROJECT")?"; then
        [ "$DRY" -eq 1 ] || { json uproject-disable "$(native_path "$UPROJECT")" VibeUE >/dev/null && changed "$(basename "$UPROJECT")"; }
      fi
      finish "Plugins/VibeUE stays on disk; delete the folder by hand if unwanted. The studio copy in
      tools/unreal-plugins/VibeUE is untouched." ;;
    blueprint-dump)
      require_project; require_node
      json uproject-disable "$(native_path "$UPROJECT")" BlueprintDumpTool --dry-run | show
      if json uproject-disable "$(native_path "$UPROJECT")" BlueprintDumpTool --dry-run | grep -q 'disabled$' && confirm "Disable BlueprintDumpTool in $(basename "$UPROJECT")?"; then
        [ "$DRY" -eq 1 ] || { json uproject-disable "$(native_path "$UPROJECT")" BlueprintDumpTool >/dev/null && changed "$(basename "$UPROJECT")"; }
      fi
      finish "Plugins/BlueprintDumpTool stays on disk; delete it by hand if unwanted. The anim-dump
      channel's dump_anim_bp / dump_blueprint need it." ;;
    anim-dump)
      require_project; require_node; require_readable_mcpjson
      json mcp-remove "$(native_path "$MCPJSON")" anim-dump --dry-run | show
      if json mcp-remove "$(native_path "$MCPJSON")" anim-dump --dry-run | grep -q 'removed$' && confirm "Remove anim-dump from DSH installer state?"; then
        [ "$DRY" -eq 1 ] || { json mcp-remove "$(native_path "$MCPJSON")" anim-dump >/dev/null && changed "installer-state"; }
      fi
      json uproject-disable "$(native_path "$UPROJECT")" UnrealMCP --dry-run | show
      if json uproject-disable "$(native_path "$UPROJECT")" UnrealMCP --dry-run | grep -q 'disabled$' && confirm "Disable UnrealMCP in $(basename "$UPROJECT")?"; then
        [ "$DRY" -eq 1 ] || { json uproject-disable "$(native_path "$UPROJECT")" UnrealMCP >/dev/null && changed "$(basename "$UPROJECT")"; }
      fi
      finish "Plugins/UnrealMCP and the host clone ($(native_path "$HOST_DIR")) stay on disk; delete them by
      hand if unwanted. Remove any anim-dump entry you added in DSH MCP settings." ;;
    animloco)
      require_project; require_node
      json uproject-disable "$(native_path "$UPROJECT")" AnimLoco --dry-run | show
      if json uproject-disable "$(native_path "$UPROJECT")" AnimLoco --dry-run | grep -q 'disabled$' && confirm "Disable AnimLoco in $(basename "$UPROJECT")?"; then
        [ "$DRY" -eq 1 ] || { json uproject-disable "$(native_path "$UPROJECT")" AnimLoco >/dev/null && changed "$(basename "$UPROJECT")"; }
      fi
      finish "Plugins/AnimLoco stays on disk. Remove the junction or copied folder separately if unwanted,
      and disable ue-studio-mcp-animloco in DSH Plugins." ;;
    *) die "remove needs 'epic', 'ue-mcp', 'vibeue', 'blueprint-dump', 'anim-dump' or 'animloco'" 2 ;;
  esac
}

# ── summary ────────────────────────────────────────────────────────────────────

finish() {
  printf '\n'
  if [ "$DRY" -eq 1 ]; then say "Result: DRY RUN — nothing was written."
  elif [ "$FAILED" -gt 0 ]; then say "Result: NOT DONE — $FAILED step(s) failed, $SKIPPED skipped."
  elif [ "$SKIPPED" -gt 0 ]; then say "Result: PARTLY DONE — $SKIPPED step(s) skipped (named above)."
  else say "Result: DONE."; fi
  [ -n "$CHANGED" ] && say "Changed:$CHANGED"
  say "$1"
}

menu() {
  cmd_status
  [ -t 0 ] || { printf '\n'; usage; exit 0; }
  cat <<'EOF'

Set up an Unreal MCP channel on this machine (nothing is written without asking):
  1) Epic's official server       (UE 5.8+)
  2) ue-mcp                       (UE 5.4–5.8, community)
  3) Remove Epic's server entry from DSH installer state
  4) Remove ue-mcp entry from DSH installer state
  5) VibeUE expansion             (UE 5.8+, on Epic's server; ships in studio)
  6) Disable VibeUE in the .uproject
  7) BlueprintDumpTool            (UE 5.4–5.8; DumpAnimBP / DumpBP; ships in studio)
  8) anim-dump channel            (chongdashu/unreal-mcp + studio dump tools; needs 7, git, uv)
  9) AnimLoco plugin              (UE 5.8+, isolated port 8017; ships in studio)
 10) Install the studio set for this engine (asks before each write)
 11) Print DSH cordis.patch.yml YAML snippet (dsh-config)
  q) Quit
EOF
  local c; read -r -p "Choice: " c
  case "$c" in
    1) cmd_epic ;;
    2) cmd_uemcp ;;
    3) TARGET=epic; cmd_remove ;;
    4) TARGET=ue-mcp; cmd_remove ;;
    5) cmd_vibeue ;;
    6) TARGET=vibeue; cmd_remove ;;
    7) cmd_blueprint_dump ;;
    8) cmd_anim_dump ;;
    9) cmd_animloco ;;
    10) cmd_install ;;
    11) cmd_dsh_config ;;
    *) exit 0 ;;
  esac
}

case "$CMD" in
  "") menu ;;
  status) cmd_status ;;
  dsh-config) cmd_dsh_config ;;
  epic) cmd_epic ;;
  ue-mcp|uemcp) cmd_uemcp ;;
  vibeue) cmd_vibeue ;;
  blueprint-dump|bpdump) cmd_blueprint_dump ;;
  anim-dump) cmd_anim_dump ;;
  animloco) cmd_animloco ;;
  install) cmd_install ;;
  remove) cmd_remove ;;
  *) die "unknown command '$CMD' (see --help)" 2 ;;
esac
[ "$FAILED" -eq 0 ] && [ "$SKIPPED" -eq 0 ] && exit 0 || exit 1
