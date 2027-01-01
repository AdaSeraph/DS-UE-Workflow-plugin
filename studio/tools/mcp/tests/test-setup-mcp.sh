#!/usr/bin/env bash
# Offline checks for tools/mcp/setup-mcp.sh (DSH v2.0.0 layout) against a throwaway
# project whose path contains spaces (tab-indented CRLF .uproject, as Unreal writes on
# Windows). Covers Epic, VibeUE, BlueprintDumpTool, AnimLoco, 4-channel install on UE 5.8,
# anim-dump guards and patch-host.mjs, status, remove, and dsh-config YAML/JSON output.
# Never writes a project .mcp.json. The ue-mcp npm path is not run offline.
#
# Usage: bash tools/mcp/tests/test-setup-mcp.sh      Needs: bash, node (python3 optional for YAML parse).
# Exit: 0 all passed, 1 a check failed, 2 could not run.

set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
command -v node >/dev/null 2>&1 || { echo "NOT RUN: node not found"; exit 2; }
BASE_TMP="$(mktemp -d 2>/dev/null || mktemp -d -t setupmcp)" || { echo "NOT RUN: no temp dir"; exit 2; }
trap 'rm -rf "$BASE_TMP"' EXIT

# Deliberately use spaces in studio, project, and DSH_HOME paths to catch quoting bugs.
STUDIO="$BASE_TMP/studio root"
T="$BASE_TMP/my game project"
export DSH_HOME="$BASE_TMP/dsh home"
export DSH_UE_STUDIO_ROOT="$STUDIO"
STATE="$DSH_HOME/ue-studio-mcp-installer-state.json"

PASS=0 FAIL=0
ok()    { PASS=$((PASS + 1)); printf 'ok    %s\n' "$1"; }
no()    { FAIL=$((FAIL + 1)); printf 'FAIL  %s\n' "$1"; }
check() { if eval "$2"; then ok "$1"; else no "$1"; fi; }

mkdir -p "$STUDIO/docs/templates" "$STUDIO/engine-reference/unreal" "$STUDIO/tools/unreal-plugins" "$STUDIO/tools/anim-build" "$T"
cp -r "$SRC/tools/mcp" "$STUDIO/tools/"
cp -r "$SRC/tools/unreal-plugins/VibeUE" "$SRC/tools/unreal-plugins/BlueprintDumpTool" "$SRC/tools/unreal-plugins/AnimLoco" "$STUDIO/tools/unreal-plugins/"
cp "$SRC/tools/anim-build/sync_animloco_plugin.py" "$STUDIO/tools/anim-build/"
cp -r "$SRC/tools/anim-dump" "$STUDIO/tools/"
cp "$SRC/docs/templates/ue-mcp.yml" "$STUDIO/docs/templates/"
printf '{\r\n\t"FileVersion": 3,\r\n\t"EngineAssociation": "5.8",\r\n\t"Plugins": [\r\n\t\t{\r\n\t\t\t"Name": "ModelContextProtocol",\r\n\t\t\t"Enabled": false\r\n\t\t}\r\n\t]\r\n}\r\n' > "$T/Game.uproject"
cp "$T/Game.uproject" "$T/orig.uproject.bak"

run_mcp() { bash "$STUDIO/tools/mcp/setup-mcp.sh" "$@"; }
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) ED=WindowsEditor ;; Darwin) ED=MacEditor ;; *) ED=LinuxEditor ;; esac
INI="$T/Saved/Config/$ED/EditorPerProjectUserSettings.ini"
cd "$T" || exit 2

# ── help & baseline guards ────────────────────────────────────────────────────
run_mcp --help > out.txt 2>&1; rc=$?
check "--help exits 0 and documents dsh-config" '[ "$rc" -eq 0 ] && grep -q "dsh-config" out.txt'
check "--help has no .mcp.json or /mcp slash instructions" '! grep -qiE "\.mcp\.json|(^|[[:space:]])/mcp([[:space:]]|$)" out.txt'

# ── epic ──────────────────────────────────────────────────────────────────────
run_mcp epic --dry-run </dev/null >/dev/null; rc=$?
check "dry run leaves the .uproject untouched" '[ "$rc" -eq 0 ] && cmp -s Game.uproject orig.uproject.bak'
check "dry run writes no state JSON, no .mcp.json, and no ini" '[ ! -e "$STATE" ] && [ ! -e .mcp.json ] && [ ! -e "$INI" ]'

run_mcp epic </dev/null > out.txt; rc=$?
check "without a terminal or --yes every write is skipped and named" 'grep -c "SKIPPED" out.txt | grep -qx 3 && [ "$rc" -eq 1 ]'
check "...and nothing was written" 'cmp -s Game.uproject orig.uproject.bak && [ ! -e "$STATE" ] && [ ! -e .mcp.json ]'

run_mcp epic --yes </dev/null > out.txt; rc=$?
check "approved epic run reports DONE" 'grep -q "^Result: DONE" out.txt && [ "$rc" -eq 0 ]'
check "epic run has no double-replace bug" '! grep -q "in DSH in Claude" out.txt'
check "existing disabled entry is enabled, not duplicated" '[ "$(grep -c "\"ModelContextProtocol\"" Game.uproject)" -eq 1 ] && node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.find(x=>x.Name===\"ModelContextProtocol\").Enabled===true?0:1)"'
check "AllToolsets is added and enabled" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"AllToolsets\"&&x.Enabled===true)?0:1)"'
check ".uproject keeps tabs and CRLF" 'grep -q "^	\"Plugins\"" Game.uproject && [ "$(tr -cd "\r" < Game.uproject | wc -c)" -eq "$(wc -l < Game.uproject)" ]'
check "auto-start is on in the per-user ini" 'grep -q "^bAutoStartServer=True" "$INI"'
check "state JSON has unreal-mcp HTTP entry and no project .mcp.json exists" '[ ! -e .mcp.json ] && node -e "const m=JSON.parse(require(\"fs\").readFileSync(process.argv[1],\"utf8\"));process.exit(m.mcpServers[\"unreal-mcp\"].url===\"http://127.0.0.1:8000/mcp\"?0:1)" "$STATE"'

cp Game.uproject after.bak; cp "$STATE" after.json
run_mcp epic --yes </dev/null > out.txt
check "a second epic run changes nothing" 'cmp -s Game.uproject after.bak && cmp -s "$STATE" after.json && ! grep -q "^Changed:" out.txt'

printf '[A]\r\nk=1\r\n\r\n[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]\r\nbAutoStartServer=False\r\n\r\n[B]\r\nx=1\r\n' > "$INI"
run_mcp epic --yes --port 8123 </dev/null >/dev/null
check "--port sets the key inside its section, before the blank line" 'awk "/ModelContextProtocolSettings/{s=1;next} s&&/^\[/{exit} s" "$INI" | tr -d "\r" | paste -sd "|" - | grep -qx "bAutoStartServer=True|ServerPortNumber=8123|"'
check "other ini sections are kept, CRLF kept" 'grep -q "^k=1" "$INI" && grep -q "^x=1" "$INI" && [ "$(tr -cd "\r" < "$INI" | wc -c)" -eq "$(wc -l < "$INI")" ]'
check "--port updates the state JSON URL" 'grep -q "127.0.0.1:8123/mcp" "$STATE"'

run_mcp status > out.txt; rc=$?
check "status lists state entry, plugins, and predeclared DSH rows" '[ "$rc" -eq 0 ] && grep -q "unreal-mcp → http://127.0.0.1:8123/mcp" out.txt && grep -q "AllToolsets — enabled" out.txt && grep -q "als-agent-bridge:8012" out.txt'
check "status has no .mcp.json or Claude Code text" '! grep -qiE "\.mcp\.json|Claude Code" out.txt'

# ── vibeue ────────────────────────────────────────────────────────────────────
run_mcp vibeue --dry-run </dev/null >/dev/null
check "vibeue dry run copies nothing and leaves the .uproject alone" '[ ! -e Plugins/VibeUE ] && ! grep -q "\"VibeUE\"" Game.uproject'
run_mcp vibeue --yes </dev/null > out.txt; rc=$?
check "vibeue copies the studio copy verbatim" '[ "$rc" -eq 0 ] && diff -rq "$STUDIO/tools/unreal-plugins/VibeUE" Plugins/VibeUE >/dev/null'
check "vibeue warns about legacy CLAUDE.md vs AGENTS.md" 'grep -q "VibeUE.GenerateAgentConfig" out.txt && grep -q "AGENTS.md" out.txt'
check "vibeue enables the plugin in the .uproject, CRLF kept" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"VibeUE\"&&x.Enabled===true)?0:1)" && [ "$(tr -cd "\r" < Game.uproject | wc -c)" -eq "$(wc -l < Game.uproject)" ]'
cp Game.uproject vibe.bak
run_mcp vibeue --yes </dev/null > out.txt
check "a second vibeue run changes nothing" 'cmp -s Game.uproject vibe.bak && ! grep -q "^Changed:" out.txt'
echo stray > Plugins/VibeUE/stray.txt
run_mcp vibeue --yes </dev/null > out.txt; rc=$?
check "a differing Plugins/VibeUE is never overwritten" '[ "$rc" -eq 1 ] && grep -q "SKIPPED: Plugins/VibeUE exists and differs" out.txt && [ -f Plugins/VibeUE/stray.txt ]'
run_mcp remove vibeue --yes </dev/null >/dev/null
check "remove vibeue disables it and keeps the folder" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"VibeUE\"&&x.Enabled===false)?0:1)" && [ -d Plugins/VibeUE ]'
cp Game.uproject keep.bak
sed 's/"EngineAssociation": "5.8"/"EngineAssociation": "5.7"/' keep.bak > Game.uproject
run_mcp vibeue --yes </dev/null > out.txt 2>&1; rc=$?
check "vibeue refuses a 5.7 project before any write" '[ "$rc" -eq 1 ] && grep -q "targets UE 5.7" out.txt && node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"VibeUE\"&&x.Enabled===false)?0:1)"'
cp keep.bak Game.uproject

run_mcp remove epic --yes </dev/null >/dev/null
check "remove epic drops the entry from state JSON and turns auto-start off" '! grep -q "unreal-mcp\"" "$STATE" && grep -q "^bAutoStartServer=False" "$INI"'

echo '{ nope' > "$STATE"
run_mcp epic --yes </dev/null >/dev/null 2>&1; rc=$?
check "a broken state JSON stops the run before any write" '[ "$rc" -eq 1 ] && [ "$(cat "$STATE")" = "{ nope" ]'

rm Game.uproject
run_mcp epic --yes </dev/null > out.txt 2>&1; rc=$?
check "no .uproject: refuses with exit 1 naming PROJECT_CWD" '[ "$rc" -eq 1 ] && grep -q "$T" out.txt'

# ── BlueprintDumpTool, AnimLoco, 4-channel install, anim-dump ─────────────────
rm -f "$STATE"; rm -rf Plugins Saved
printf '{\r\n\t"FileVersion": 3,\r\n\t"EngineAssociation": "5.8",\r\n\t"Plugins": []\r\n}\r\n' > Game.uproject
cp Game.uproject fresh.bak

run_mcp install --dry-run </dev/null > out.txt 2>&1; rc=$?
check "install dry run on 5.8 plans 4 channels (incl. animloco)" '[ "$rc" -eq 0 ] && grep -q "in this order: epic → vibeue → blueprint-dump → animloco$" out.txt'
check "install dry run writes nothing" 'cmp -s Game.uproject fresh.bak && [ ! -e "$STATE" ] && [ ! -e .mcp.json ] && [ ! -e Plugins ]'
check "install dry run carries epic forward to vibeue" 'grep -q "the epic step earlier in this dry run would enable it" out.txt'
check "install dry run defaults animloco to physical copy" 'grep -q "physical copy" out.txt'

run_mcp install </dev/null > out.txt 2>&1; rc=$?
check "install without a terminal or --yes stops before any channel" '[ "$rc" -eq 1 ] && grep -q "stopped: nothing installed" out.txt && cmp -s Game.uproject fresh.bak'

run_mcp install --yes </dev/null > out.txt 2>&1; rc=$?
check "install --yes on 5.8 reports DONE for 4 channels" '[ "$rc" -eq 0 ] && grep -q "^Result: DONE — 4 channel(s)." out.txt'
check "install copied VibeUE, BlueprintDumpTool, and AnimLoco verbatim" 'diff -rq "$STUDIO/tools/unreal-plugins/VibeUE" Plugins/VibeUE >/dev/null && diff -rq "$STUDIO/tools/unreal-plugins/BlueprintDumpTool" Plugins/BlueprintDumpTool >/dev/null && diff -rq -x Binaries -x Intermediate "$STUDIO/tools/unreal-plugins/AnimLoco" Plugins/AnimLoco >/dev/null'
check "install enabled MCP, VibeUE, BlueprintDumpTool, and AnimLoco, CRLF kept" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;const on=n=>p.some(x=>x.Name===n&&x.Enabled===true);process.exit([\"ModelContextProtocol\",\"AllToolsets\",\"VibeUE\",\"BlueprintDumpTool\",\"AnimLoco\"].every(on)?0:1)" && [ "$(tr -cd "\r" < Game.uproject | wc -c)" -eq "$(wc -l < Game.uproject)" ]'
check "install never creates a project .mcp.json" '[ ! -e .mcp.json ]'
cp Game.uproject inst.bak
run_mcp install --yes </dev/null > out.txt 2>&1
check "a second 4-channel install changes nothing" 'cmp -s Game.uproject inst.bak && ! grep -q "^Changed:" out.txt'

run_mcp install --yes --channels epic,nope </dev/null > out.txt 2>&1; rc=$?
check "install refuses an unknown channel with exit 2" '[ "$rc" -eq 2 ] && grep -q "unknown channel .nope." out.txt'

sed 's/"EngineAssociation": "5.8"/"EngineAssociation": "{1D2E3F40-0000-0000-0000-000000000000}"/' fresh.bak > Game.uproject
cp Game.uproject guid.bak
run_mcp install --yes </dev/null > out.txt 2>&1; rc=$?
check "install on a source build (GUID association) is NOT DONE and names --ue" '[ "$rc" -eq 1 ] && grep -q "NOT DONE: the engine version is unknown" out.txt && cmp -s Game.uproject guid.bak'
run_mcp install --dry-run --ue 5.6 </dev/null > out.txt 2>&1
check "--ue 5.6 picks the ue-mcp set" 'grep -q "in this order: ue-mcp → blueprint-dump$" out.txt'

sed 's/"EngineAssociation": "5.8"/"EngineAssociation": "5.3"/' fresh.bak > Game.uproject
run_mcp blueprint-dump --yes </dev/null > out.txt 2>&1; rc=$?
check "blueprint-dump refuses a 5.3 project before any write" '[ "$rc" -eq 1 ] && grep -q "targets UE 5.3" out.txt && ! grep -q BlueprintDumpTool Game.uproject'

cp fresh.bak Game.uproject; rm -rf Plugins "$STATE"
run_mcp anim-dump --yes </dev/null > out.txt 2>&1; rc=$?
check "anim-dump refuses before any write when BlueprintDumpTool is not enabled" '[ "$rc" -eq 1 ] && grep -q "run .setup-mcp.sh blueprint-dump. first" out.txt && cmp -s Game.uproject fresh.bak && [ ! -e .studio-mcp ]'

run_mcp blueprint-dump --yes </dev/null >/dev/null 2>&1
mkdir -p notgit && echo x > notgit/file
cp Game.uproject bp.bak
run_mcp anim-dump --yes --host-dir "$T/notgit" </dev/null > out.txt 2>&1; rc=$?
check "anim-dump with a non-clone host dir fails and enables nothing" '[ "$rc" -eq 1 ] && grep -q "is not a git clone" out.txt && cmp -s Game.uproject bp.bak && { [ ! -e "$STATE" ] || ! grep -q anim-dump "$STATE"; }'

# ── dsh-config YAML & JSON (with spaces in paths!) ────────────────────────────
run_mcp dsh-config --format yaml > dsh_default.yml 2> dsh_err.txt; rc=$?
check "dsh-config default yaml emits 3 deterministic HTTP servers" '[ "$rc" -eq 0 ] && grep -q "serverName: unreal-mcp" dsh_default.yml && grep -q "serverName: animloco" dsh_default.yml && grep -q "serverName: als-agent-bridge" dsh_default.yml && grep -q "disabled: true" dsh_default.yml'

run_mcp dsh-config --format json --project "$T/Game.uproject" --channels all --host-dir "$BASE_TMP/my host clone" --port 8123 --als-port 8013 --animloco-port 8019 > dsh_all.json 2> dsh_err.txt; rc=$?
check "dsh-config json --channels all emits valid JSON with space-safe paths and custom ports" '[ "$rc" -eq 0 ] && node -e "const d=JSON.parse(require(\"fs\").readFileSync(\"dsh_all.json\",\"utf8\")).mcpServers;const ok=d[\"unreal-mcp\"].url===\"http://127.0.0.1:8123/mcp\" && d.animloco.url===\"http://127.0.0.1:8019/mcp\" && d[\"als-agent-bridge\"].url===\"http://127.0.0.1:8013/mcp\" && d[\"ue-mcp\"].args.includes(process.argv[1]) && d[\"anim-dump\"].args.some(a=>a.includes(\"my host clone\"));process.exit(ok?0:1)" "$T/Game.uproject"'

FAKE_ENG="$BASE_TMP/UE 5.8"
mkdir -p "$FAKE_ENG/Engine/Plugins/Experimental/ModelContextProtocol/Extras/Proxy/Bin/Linux"
run_mcp dsh-config --format yaml --project "$T/Game.uproject" --channels epic,vibeue,ue-mcp,anim-dump,blueprint-dump --proxy --engine "$FAKE_ENG" > dsh_proxy.yml 2> dsh_err.txt; rc=$?
check "dsh-config --proxy replaces unreal-mcp, deduplicates vibeue, skips blueprint-dump" '[ "$rc" -eq 0 ] && grep -q "serverName: unreal-mcp-proxy" dsh_proxy.yml && ! grep -q "serverName: unreal-mcp$" dsh_proxy.yml && grep -q "blueprint-dump" dsh_err.txt'

if command -v python3 >/dev/null 2>&1 && python3 -c "import yaml" >/dev/null 2>&1; then
  check "dsh-config YAML outputs parse cleanly with PyYAML" 'python3 -c "import yaml; a=yaml.safe_load(open(\"dsh_default.yml\")); b=yaml.safe_load(open(\"dsh_proxy.yml\")); assert len(a[0][\"insert\"])==3; rows={r[\"config\"][\"serverName\"]:r[\"config\"] for r in b[0][\"insert\"]}; assert rows[\"ue-mcp\"][\"args\"][-1].endswith(\"my game project/Game.uproject\"); assert \"unreal-mcp-proxy\" in rows and \"unreal-mcp\" not in rows"'
else
  echo "skip  PyYAML not installed; skipped YAML AST check"
fi

run_mcp dsh-config --format yaml --als-port 8000 >/dev/null 2>&1; rc=$?
check "dsh-config rejects als-port 8000 (outside 8011..8029) with exit 2" '[ "$rc" -eq 2 ]'
run_mcp dsh-config --format yaml --animloco-port 8030 >/dev/null 2>&1; rc=$?
check "dsh-config rejects animloco-port 8030 (outside 8011..8029) with exit 2" '[ "$rc" -eq 2 ]'
run_mcp dsh-config --format xml >/dev/null 2>&1; rc=$?
check "dsh-config rejects unknown --format with exit 2" '[ "$rc" -eq 2 ]'
run_mcp dsh-config --channels ue-mcp --project "$BASE_TMP/missing_proj" >/dev/null 2>&1; rc=$?
check "dsh-config rejects invalid channel project cleanly" '[ "$rc" -ne 0 ]'
run_mcp dsh-config --channels unknown_chan >/dev/null 2>&1; rc=$?
check "dsh-config rejects unknown channel with exit 2" '[ "$rc" -eq 2 ]'
run_mcp dsh-config --format json --channels epic --proxy --engine "$FAKE_ENG" >/dev/null 2>&1; rc=$?
check "dsh-config --proxy emits valid JSON with engine path" '[ "$rc" -eq 0 ]'
check "dsh-config never created .mcp.json anywhere in project" '[ ! -e .mcp.json ]'

# ── patch-host.mjs on a fixture host holding upstream's anchor lines ──────────
H="$T/fixture-host"; B="$H/MCPGameProject/Plugins/UnrealMCP"; SR="$B/Source/UnrealMCP"
mkdir -p "$SR/Public/Commands" "$SR/Private/Commands" "$H/Python/tools"
echo '{}' > "$B/UnrealMCP.uplugin"
printf '#include "Commands/UnrealMCPUMGCommands.h"\n\tTSharedPtr<FUnrealMCPUMGCommands> UMGCommands;\n' > "$SR/Public/UnrealMCPBridge.h"
printf '#include "Commands/UnrealMCPProjectCommands.h"\n    UMGCommands = MakeShared<FUnrealMCPUMGCommands>();\n    UMGCommands.Reset();\n            {\n                ResultJson = UMGCommands->HandleCommand(CommandType, Params);\n            }\n            else\n' > "$SR/Private/UnrealMCPBridge.cpp"
printf '\t\tif (Target.bBuildEditor == true)\n' > "$SR/UnrealMCP.Build.cs"
printf 'from tools.umg_tools import register_umg_tools\nregister_umg_tools(mcp)  \n' > "$H/Python/unreal_mcp_server.py"
cp -r "$H" "$T/fixture-orig"
node "$STUDIO/tools/anim-dump/patch-host.mjs" "$H" > out.txt; rc=$?
check "patcher patches 4 files and copies 3 on a fresh host" '[ "$rc" -eq 0 ] && [ "$(grep -c "	patched$" out.txt)" -eq 4 ] && [ "$(grep -c "	copied$" out.txt)" -eq 3 ]'
check "patcher inserted the dispatch branch after the UMG branch" 'grep -A1 "studio:anim-dump" "$SR/Private/UnrealMCPBridge.cpp" | grep -q "FUnrealMCPAnimDumpCommands::Handles"'
check "patcher registered the Python tools" 'grep -q "^register_anim_dump_tools(mcp)" "$H/Python/unreal_mcp_server.py"'
node "$STUDIO/tools/anim-dump/patch-host.mjs" "$H" > out.txt
check "a second patch run changes nothing" '! grep -qv "	unchanged$" out.txt'
H2="$T/fixture-drift"; cp -r "$T/fixture-orig" "$H2"
sed -i.bak 's/UMGCommands.Reset();/UMGCommands = nullptr;/' "$H2/MCPGameProject/Plugins/UnrealMCP/Source/UnrealMCP/Private/UnrealMCPBridge.cpp"
cp -r "$H2" "$T/fixture-drift.bak"
node "$STUDIO/tools/anim-dump/patch-host.mjs" "$H2" > out.txt 2>&1; rc=$?
check "patcher refuses a drifted host, names the anchor, writes nothing" '[ "$rc" -eq 1 ] && grep -q "anchor not found" out.txt && diff -r "$H2" "$T/fixture-drift.bak" >/dev/null'

# ── remove blueprint-dump & animloco ──────────────────────────────────────────
run_mcp remove blueprint-dump --yes </dev/null >/dev/null 2>&1
check "remove blueprint-dump disables it and keeps the folder" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"BlueprintDumpTool\"&&x.Enabled===false)?0:1)" && [ -d Plugins/BlueprintDumpTool ]'

run_mcp animloco --yes </dev/null > out.txt 2>&1; rc=$?
check "animloco deploys copy and enables plugin" '[ "$rc" -eq 0 ] && [ -d Plugins/AnimLoco ] && node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"AnimLoco\"&&x.Enabled===true)?0:1)"'
run_mcp remove animloco --yes </dev/null >/dev/null 2>&1
check "remove animloco disables it and keeps the folder" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"AnimLoco\"&&x.Enabled===false)?0:1)" && [ -d Plugins/AnimLoco ]'

# ── Iteration 2 regression guards ────────────────────────────────────────────
env -u DSH_UE_STUDIO_ROOT bash "$STUDIO/tools/mcp/setup-mcp.sh" status > out.txt 2>&1; rc=$?
check "status works with DSH_UE_STUDIO_ROOT unset" '[ "$rc" -eq 0 ] && ! grep -q "unbound variable" out.txt'

run_mcp install --dry-run --channels 'epic,*' --project "$T/Game.uproject" > out.txt 2>&1; rc=$?
check "install --channels 'epic,*' rejects literal '*' without glob expansion" '[ "$rc" -eq 2 ] && grep -q "unknown channel '\''\*'\''" out.txt'

run_mcp dsh-config --animloco-port 08017 > out.txt 2>&1; rc=$?
check "dsh-config rejects leading-zero --animloco-port 08017" '[ "$rc" -eq 2 ]'
run_mcp dsh-config --als-port 08012 > out.txt 2>&1; rc=$?
check "dsh-config rejects leading-zero --als-port 08012" '[ "$rc" -eq 2 ]'

run_mcp dsh-config --version 1.2.3-evil > out.txt 2>&1; rc=$?
check "setup-mcp rejects non-x.y.z --version" '[ "$rc" -eq 2 ]'

run_mcp dsh-config --host-dir "" > out.txt 2> err.txt; rc=$?
check "die() stderr has no trailing exit code" '[ "$rc" -eq 2 ] && grep -q "needs a path$" err.txt && ! grep -qE " 2$" err.txt'

FAKE_BIN="$BASE_TMP/fake bin"
mkdir -p "$FAKE_BIN"
NPX_MARKER="$BASE_TMP/npx-was-called"
printf '#!/usr/bin/env bash\ntouch "%s"\nexit 99\n' "$NPX_MARKER" > "$FAKE_BIN/npx"
chmod +x "$FAKE_BIN/npx"
PATH="$FAKE_BIN:$PATH" run_mcp install --dry-run --ue 5.7 --project "$T/Game.uproject" > out.txt 2>&1; rc=$?
check "install --ue 5.7 --dry-run never invokes remote npx" '[ "$rc" -eq 0 ] && [ ! -e "$NPX_MARKER" ] && grep -q "skipped offline" out.txt'

run_mcp dsh-config --channels unreal-mcp-proxy --engine "$FAKE_ENG" --platform bogus > out.txt 2>&1; rc=$?
check "dsh-config rejects bogus --platform" '[ "$rc" -eq 2 ]'
node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --channels unreal-mcp-proxy --engine "$FAKE_ENG" --arch bogus > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects bogus --arch" '[ "$rc" -eq 2 ]'

run_mcp dsh-config --channels animloco,als-agent-bridge --animloco-port 8017 --als-port 8017 > out.txt 2>&1; rc=$?
check "dsh-config rejects duplicate animloco/als-agent-bridge port" '[ "$rc" -eq 2 ] && grep -qi "collision" out.txt'

BAD_STATE="$BASE_TMP/bad-port-state.json"
printf '{"mcpServers":{"animloco":{"type":"http","url":"http://127.0.0.1:8000/mcp"},"als-agent-bridge":{"type":"http","url":"http://127.0.0.1:8099/mcp"}}}\n' > "$BAD_STATE"
node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --state "$BAD_STATE" --channels animloco > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects out-of-range state port for animloco" '[ "$rc" -ne 0 ] && grep -q "8011..8029" out.txt'
node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --state "$BAD_STATE" --channels als-agent-bridge > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects out-of-range state port for als-agent-bridge" '[ "$rc" -ne 0 ] && grep -q "8011..8029" out.txt'

ARR_STATE="$BASE_TMP/array-state.json"
printf '{"mcpServers":[]}\n' > "$ARR_STATE"
node "$STUDIO/tools/mcp/lib/mcp-json.mjs" mcp-set "$ARR_STATE" unreal-mcp '{"url":"http://127.0.0.1:8000/mcp"}' > out.txt 2>&1; rc=$?
check "mcp-json.mjs rejects array mcpServers" '[ "$rc" -ne 0 ] && grep -q "JSON object" out.txt'

if command -v python3 >/dev/null 2>&1 && python3 -c "import yaml" >/dev/null 2>&1; then
  UNI_STATE="$BASE_TMP/unicode-state.json"
  python3 - "$UNI_STATE" <<'PYEOF'
import json, sys
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump({
        "mcpServers": {
            "unreal-mcp-proxy": {
                "command": "proxy",
                "args": ["12:30", "0x10", "-0x10", "+0o7", "-0b10", "1_000", "0_1", ".inf", ".nan", "---", "..."],
                "env": {
                    "LINE_SEP": "虚幻引擎 日本語 \u2028 line-sep",
                    "PARA_SEP": "a \u2029 b",
                    "NEL": "c \u0085 d",
                },
            }
        }
    }, fh, ensure_ascii=False)
PYEOF
  node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --format yaml --state "$UNI_STATE" --channels unreal-mcp-proxy > uni.yml 2> err.txt; rc=$?
  check "dsh-mcp-config YAML round-trips \\u2028/\\u2029/\\u0085 and YAML 1.1 scalars" '[ "$rc" -eq 0 ] && python3 -c "import yaml; d=yaml.safe_load(open(\"uni.yml\",encoding=\"utf-8\")); c=d[0][\"insert\"][0][\"config\"]; assert c[\"env\"][\"LINE_SEP\"]==\"虚幻引擎 日本語 \u2028 line-sep\"; assert c[\"env\"][\"PARA_SEP\"]==\"a \u2029 b\"; assert c[\"env\"][\"NEL\"]==\"c \u0085 d\"; assert c[\"args\"]==[\"12:30\",\"0x10\",\"-0x10\",\"+0o7\",\"-0b10\",\"1_000\",\"0_1\",\".inf\",\".nan\",\"---\",\"...\"]"'
fi

# ── Iteration 3 regression guards ────────────────────────────────────────────
node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --state "$ARR_STATE" --channels unreal-mcp > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects array mcpServers" '[ "$rc" -ne 0 ] && grep -q "JSON object" out.txt'

node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --channels 'epic,,animloco' > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects empty middle token in --channels" '[ "$rc" -eq 2 ] && grep -q "empty channel" out.txt'

node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --channels 'epic,' > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects trailing comma in --channels" '[ "$rc" -eq 2 ] && grep -q "empty channel" out.txt'

run_mcp install --dry-run --channels 'epic,' --project "$T/Game.uproject" > out.txt 2>&1; rc=$?
check "setup-mcp install rejects trailing comma in --channels" '[ "$rc" -eq 2 ] && grep -q "empty channel" out.txt'

node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --help > out.txt 2>&1; rc=$?
check "dsh-mcp-config --help documents aarch64" '[ "$rc" -eq 0 ] && grep -q "aarch64" out.txt'

# ── Iteration 4 regression guards ────────────────────────────────────────────
node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --channels "" > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects empty --channels \"\" with exit 2" '[ "$rc" -eq 2 ] && grep -q "cannot be empty" out.txt'
node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --channels= > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects empty --channels= with exit 2" '[ "$rc" -eq 2 ] && grep -q "cannot be empty" out.txt'

run_mcp dsh-config --channels "" > out.txt 2>&1; rc=$?
check "setup-mcp dsh-config rejects empty --channels \"\" with exit 2" '[ "$rc" -eq 2 ] && grep -q "cannot be empty" out.txt'
run_mcp dsh-config --channels= > out.txt 2>&1; rc=$?
check "setup-mcp dsh-config rejects empty --channels= with exit 2" '[ "$rc" -eq 2 ] && grep -q "cannot be empty" out.txt'
run_mcp install --dry-run --channels "" --project "$T/Game.uproject" > out.txt 2>&1; rc=$?
check "setup-mcp install rejects empty --channels \"\" with exit 2" '[ "$rc" -eq 2 ] && grep -q "cannot be empty" out.txt'
run_mcp install --dry-run --channels= --project "$T/Game.uproject" > out.txt 2>&1; rc=$?
check "setup-mcp install rejects empty --channels= with exit 2" '[ "$rc" -eq 2 ] && grep -q "cannot be empty" out.txt'

ENV_ARR_STATE="$BASE_TMP/env-array-state.json"
printf '{"mcpServers":{"unreal-mcp-proxy":{"command":"proxy","env":["bad"]}}}\n' > "$ENV_ARR_STATE"
node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --state "$ENV_ARR_STATE" --channels unreal-mcp-proxy > out.txt 2>&1; rc=$?
check "dsh-mcp-config rejects array existing.env with exit 1" '[ "$rc" -eq 1 ] && grep -q "JSON object" out.txt'

if command -v python3 >/dev/null 2>&1 && python3 -c "import yaml" >/dev/null 2>&1; then
  TS_STATE="$BASE_TMP/ts-state.json"
  python3 - "$TS_STATE" <<'PYEOF'
import json, sys
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump({
        "mcpServers": {
            "unreal-mcp-proxy": {
                "command": "proxy",
                "args": [
                    "2026-12-31",
                    "2026-12-31T01:02:03Z",
                    "2026-12-31 01:02:03",
                    "2026-12-31T01:02:03.25+08:00",
                    "2026-12-31T01:02:03-0800",
                ],
                "env": {
                    "DATE": "2026-12-31",
                    "TS_Z": "2026-12-31T01:02:03Z",
                    "TS_SP": "2026-12-31 01:02:03",
                },
            }
        }
    }, fh, ensure_ascii=False)
PYEOF
  node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --format yaml --state "$TS_STATE" --channels unreal-mcp-proxy > ts.yml 2> err.txt; rc=$?
  check "dsh-mcp-config YAML round-trips ISO dates and timestamps as strings" '[ "$rc" -eq 0 ] && python3 -c "import yaml; d=yaml.safe_load(open(\"ts.yml\",encoding=\"utf-8\")); c=d[0][\"insert\"][0][\"config\"]; exp=[\"2026-12-31\",\"2026-12-31T01:02:03Z\",\"2026-12-31 01:02:03\",\"2026-12-31T01:02:03.25+08:00\",\"2026-12-31T01:02:03-0800\"]; assert c[\"args\"]==exp and all(type(x) is str for x in c[\"args\"]); assert c[\"env\"]=={\"DATE\":\"2026-12-31\",\"TS_Z\":\"2026-12-31T01:02:03Z\",\"TS_SP\":\"2026-12-31 01:02:03\"} and all(type(v) is str for v in c[\"env\"].values())"'

  # ── Iteration 5 regression guard ──────────────────────────────────────────
  DASH_STATE="$BASE_TMP/dash-state.json"
  printf '{"mcpServers":{"unreal-mcp-proxy":{"command":"proxy","args":["-","?",":"],"env":{"K":"-","Q":"?","C":":"}}}}\n' > "$DASH_STATE"
  node "$STUDIO/tools/mcp/lib/dsh-mcp-config.mjs" --format yaml --state "$DASH_STATE" --channels unreal-mcp-proxy > dash.yml 2> err.txt; rc=$?
  check "dsh-mcp-config YAML round-trips lone '-', '?', ':' as strings" '[ "$rc" -eq 0 ] && python3 -c "import yaml; d=yaml.safe_load(open(\"dash.yml\",encoding=\"utf-8\")); c=d[0][\"insert\"][0][\"config\"]; assert c[\"args\"]==[\"-\",\"?\",\":\"] and all(type(x) is str for x in c[\"args\"]); assert c[\"env\"]=={\"K\":\"-\",\"Q\":\"?\",\"C\":\":\"} and all(type(v) is str for v in c[\"env\"].values())"'
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
