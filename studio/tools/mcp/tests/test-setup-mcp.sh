#!/usr/bin/env bash
# Offline checks for tools/mcp/setup-mcp.sh against a throwaway copy of the project
# (a fake .uproject, tab-indented with CRLF line endings, as the editor writes it on
# Windows). Covers the Epic path, VibeUE, BlueprintDumpTool, install, the anim-dump guards and
# patcher (on a fixture host), status and remove. The ue-mcp path is not run here:
# it downloads ue-mcp from npm; check it by hand with `setup-mcp.sh ue-mcp --dry-run`.
#
# Usage: bash tools/mcp/tests/test-setup-mcp.sh      Needs: bash, node.
# Exit: 0 all passed, 1 a check failed, 2 could not run.

set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
command -v node >/dev/null 2>&1 || { echo "NOT RUN: node not found"; exit 2; }
T="$(mktemp -d 2>/dev/null || mktemp -d -t setupmcp)" || { echo "NOT RUN: no temp dir"; exit 2; }
trap 'rm -r "$T"' EXIT

PASS=0 FAIL=0
ok()  { PASS=$((PASS + 1)); printf 'ok    %s\n' "$1"; }
no()  { FAIL=$((FAIL + 1)); printf 'FAIL  %s\n' "$1"; }
check() { if eval "$2"; then ok "$1"; else no "$1"; fi; }

mkdir -p "$T/.claude/docs/templates" "$T/tools"
cp -r "$SRC/tools/mcp" "$T/tools/"
mkdir -p "$T/tools/unreal-plugins" && cp -r "$SRC/tools/unreal-plugins/VibeUE" "$SRC/tools/unreal-plugins/BlueprintDumpTool" "$T/tools/unreal-plugins/"
cp -r "$SRC/tools/anim-dump" "$T/tools/"
cp "$SRC/.claude/docs/templates/ue-mcp.yml" "$T/.claude/docs/templates/"
printf '{\r\n\t"FileVersion": 3,\r\n\t"EngineAssociation": "5.8",\r\n\t"Plugins": [\r\n\t\t{\r\n\t\t\t"Name": "ModelContextProtocol",\r\n\t\t\t"Enabled": false\r\n\t\t}\r\n\t]\r\n}\r\n' > "$T/Game.uproject"
cp "$T/Game.uproject" "$T/orig.uproject.bak"
RUN="bash $T/tools/mcp/setup-mcp.sh"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) ED=WindowsEditor ;; Darwin) ED=MacEditor ;; *) ED=LinuxEditor ;; esac
INI="$T/Saved/Config/$ED/EditorPerProjectUserSettings.ini"
cd "$T" || exit 2

$RUN epic --dry-run </dev/null >/dev/null
check "dry run leaves the .uproject untouched" 'cmp -s Game.uproject orig.uproject.bak'
check "dry run writes no .mcp.json and no ini" '[ ! -e .mcp.json ] && [ ! -e "$INI" ]'

$RUN epic </dev/null > out.txt; rc=$?
check "without a terminal or --yes every write is skipped and named" 'grep -c "SKIPPED" out.txt | grep -qx 3 && [ "$rc" -eq 1 ]'
check "...and nothing was written" 'cmp -s Game.uproject orig.uproject.bak && [ ! -e .mcp.json ]'

$RUN epic --yes </dev/null > out.txt; rc=$?
check "approved run reports DONE" 'grep -q "^Result: DONE" out.txt && [ "$rc" -eq 0 ]'
check "existing disabled entry is enabled, not duplicated" '[ "$(grep -c "\"ModelContextProtocol\"" Game.uproject)" -eq 1 ] && node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.find(x=>x.Name===\"ModelContextProtocol\").Enabled===true?0:1)"'
check "AllToolsets is added and enabled" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"AllToolsets\"&&x.Enabled===true)?0:1)"'
check ".uproject keeps tabs and CRLF" 'grep -q "^	\"Plugins\"" Game.uproject && [ "$(tr -cd "\r" < Game.uproject | wc -c)" -eq "$(wc -l < Game.uproject)" ]'
check "auto-start is on in the per-user ini" 'grep -q "^bAutoStartServer=True" "$INI"'
check ".mcp.json has the unreal-mcp HTTP entry" 'node -e "const m=JSON.parse(require(\"fs\").readFileSync(\".mcp.json\",\"utf8\"));process.exit(m.mcpServers[\"unreal-mcp\"].url===\"http://127.0.0.1:8000/mcp\"?0:1)"'

cp Game.uproject after.bak; cp .mcp.json after.json
$RUN epic --yes </dev/null > out.txt
check "a second run changes nothing" 'cmp -s Game.uproject after.bak && cmp -s .mcp.json after.json && ! grep -q "^Changed:" out.txt'

printf '[A]\r\nk=1\r\n\r\n[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]\r\nbAutoStartServer=False\r\n\r\n[B]\r\nx=1\r\n' > "$INI"
$RUN epic --yes --port 8123 </dev/null >/dev/null
check "--port sets the key inside its section, before the blank line" 'awk "/ModelContextProtocolSettings/{s=1;next} s&&/^\[/{exit} s" "$INI" | tr -d "\r" | paste -sd "|" - | grep -qx "bAutoStartServer=True|ServerPortNumber=8123|"'
check "other ini sections are kept, CRLF kept" 'grep -q "^k=1" "$INI" && grep -q "^x=1" "$INI" && [ "$(tr -cd "\r" < "$INI" | wc -c)" -eq "$(wc -l < "$INI")" ]'
check "--port updates the .mcp.json URL" 'grep -q "127.0.0.1:8123/mcp" .mcp.json'

$RUN status > out.txt
check "status lists the entry and the plugins" 'grep -q "unreal-mcp → http://127.0.0.1:8123/mcp" out.txt && grep -q "AllToolsets — enabled" out.txt'

$RUN vibeue --dry-run </dev/null >/dev/null
check "vibeue dry run copies nothing and leaves the .uproject alone" '[ ! -e Plugins/VibeUE ] && ! grep -q "\"VibeUE\"" Game.uproject'
$RUN vibeue --yes </dev/null > out.txt; rc=$?
check "vibeue copies the repository copy verbatim" '[ "$rc" -eq 0 ] && diff -rq tools/unreal-plugins/VibeUE Plugins/VibeUE >/dev/null'
check "vibeue enables the plugin in the .uproject, CRLF kept" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"VibeUE\"&&x.Enabled===true)?0:1)" && [ "$(tr -cd "\r" < Game.uproject | wc -c)" -eq "$(wc -l < Game.uproject)" ]'
cp Game.uproject vibe.bak
$RUN vibeue --yes </dev/null > out.txt
check "a second vibeue run changes nothing" 'cmp -s Game.uproject vibe.bak && ! grep -q "^Changed:" out.txt'
echo stray > Plugins/VibeUE/stray.txt
$RUN vibeue --yes </dev/null > out.txt; rc=$?
check "a differing Plugins/VibeUE is never overwritten" '[ "$rc" -eq 1 ] && grep -q "SKIPPED: Plugins/VibeUE exists and differs" out.txt && [ -f Plugins/VibeUE/stray.txt ]'
$RUN remove vibeue --yes </dev/null >/dev/null
check "remove vibeue disables it and keeps the folder" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"VibeUE\"&&x.Enabled===false)?0:1)" && [ -d Plugins/VibeUE ]'
cp Game.uproject keep.bak
sed 's/"EngineAssociation": "5.8"/"EngineAssociation": "5.7"/' keep.bak > Game.uproject
$RUN vibeue --yes </dev/null > out.txt 2>&1; rc=$?
check "vibeue refuses a 5.7 project before any write" '[ "$rc" -eq 1 ] && grep -q "targets UE 5.7" out.txt && node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"VibeUE\"&&x.Enabled===false)?0:1)"'
cp keep.bak Game.uproject

$RUN remove epic --yes </dev/null >/dev/null
check "remove epic drops the entry and turns auto-start off" '! grep -q "unreal-mcp\"" .mcp.json && grep -q "^bAutoStartServer=False" "$INI"'

echo '{ nope' > .mcp.json
$RUN epic --yes </dev/null >/dev/null 2>&1; rc=$?
check "a broken .mcp.json stops the run before any write" '[ "$rc" -eq 1 ] && [ "$(cat .mcp.json)" = "{ nope" ]'

rm Game.uproject
$RUN epic --yes </dev/null >/dev/null 2>&1; rc=$?
check "no .uproject: refuses with exit 1" '[ "$rc" -eq 1 ]'

# ── BlueprintDumpTool, install, anim-dump ─────────────────────────────────────
rm -f .mcp.json; rm -rf Plugins Saved
printf '{\r\n\t"FileVersion": 3,\r\n\t"EngineAssociation": "5.8",\r\n\t"Plugins": []\r\n}\r\n' > Game.uproject
cp Game.uproject fresh.bak

$RUN install --dry-run </dev/null > out.txt 2>&1; rc=$?
check "install dry run on 5.8 plans epic → vibeue → blueprint-dump" '[ "$rc" -eq 0 ] && grep -q "in this order: epic → vibeue → blueprint-dump$" out.txt'
check "install dry run writes nothing" 'cmp -s Game.uproject fresh.bak && [ ! -e .mcp.json ] && [ ! -e Plugins ]'
check "install dry run carries epic forward to vibeue" 'grep -q "the epic step earlier in this dry run would enable it" out.txt'

$RUN install </dev/null > out.txt 2>&1; rc=$?
check "install without a terminal or --yes stops before any channel" '[ "$rc" -eq 1 ] && grep -q "stopped: nothing installed" out.txt && cmp -s Game.uproject fresh.bak'

$RUN install --yes </dev/null > out.txt 2>&1; rc=$?
check "install --yes on 5.8 reports DONE for 3 channels" '[ "$rc" -eq 0 ] && grep -q "^Result: DONE — 3 channel(s)." out.txt'
check "install copied both plugins verbatim" 'diff -rq tools/unreal-plugins/VibeUE Plugins/VibeUE >/dev/null && diff -rq tools/unreal-plugins/BlueprintDumpTool Plugins/BlueprintDumpTool >/dev/null'
check "install enabled MCP, VibeUE and BlueprintDumpTool, CRLF kept" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;const on=n=>p.some(x=>x.Name===n&&x.Enabled===true);process.exit([\"ModelContextProtocol\",\"AllToolsets\",\"VibeUE\",\"BlueprintDumpTool\"].every(on)?0:1)" && [ "$(tr -cd "\r" < Game.uproject | wc -c)" -eq "$(wc -l < Game.uproject)" ]'
cp Game.uproject inst.bak
$RUN install --yes </dev/null > out.txt 2>&1
check "a second install changes nothing" 'cmp -s Game.uproject inst.bak && ! grep -q "^Changed:" out.txt'

$RUN install --yes --channels epic,nope </dev/null > out.txt 2>&1; rc=$?
check "install refuses an unknown channel with exit 2" '[ "$rc" -eq 2 ] && grep -q "unknown channel .nope." out.txt'

sed 's/"EngineAssociation": "5.8"/"EngineAssociation": "{1D2E3F40-0000-0000-0000-000000000000}"/' fresh.bak > Game.uproject
cp Game.uproject guid.bak
$RUN install --yes </dev/null > out.txt 2>&1; rc=$?
check "install on a source build (GUID association) is NOT DONE and names --ue" '[ "$rc" -eq 1 ] && grep -q "NOT DONE: the engine version is unknown" out.txt && cmp -s Game.uproject guid.bak'
$RUN install --dry-run --ue 5.6 </dev/null > out.txt 2>&1
check "--ue 5.6 picks the ue-mcp set" 'grep -q "in this order: ue-mcp → blueprint-dump$" out.txt'

sed 's/"EngineAssociation": "5.8"/"EngineAssociation": "5.3"/' fresh.bak > Game.uproject
$RUN blueprint-dump --yes </dev/null > out.txt 2>&1; rc=$?
check "blueprint-dump refuses a 5.3 project before any write" '[ "$rc" -eq 1 ] && grep -q "targets UE 5.3" out.txt && ! grep -q BlueprintDumpTool Game.uproject'

cp fresh.bak Game.uproject; rm -rf Plugins
$RUN anim-dump --yes </dev/null > out.txt 2>&1; rc=$?
check "anim-dump refuses before any write when BlueprintDumpTool is not enabled" '[ "$rc" -eq 1 ] && grep -q "run .setup-mcp.sh blueprint-dump. first" out.txt && cmp -s Game.uproject fresh.bak && [ ! -e .studio-mcp ]'

$RUN blueprint-dump --yes </dev/null >/dev/null 2>&1
mkdir -p notgit && echo x > notgit/file
cp Game.uproject bp.bak
$RUN anim-dump --yes --host-dir "$T/notgit" </dev/null > out.txt 2>&1; rc=$?
check "anim-dump with a non-clone host dir fails and enables nothing" '[ "$rc" -eq 1 ] && grep -q "is not a git clone" out.txt && cmp -s Game.uproject bp.bak && { [ ! -e .mcp.json ] || ! grep -q anim-dump .mcp.json; }'

# patch-host.mjs on a fixture host holding upstream's anchor lines
H="$T/fixture-host"; B="$H/MCPGameProject/Plugins/UnrealMCP"; SR="$B/Source/UnrealMCP"
mkdir -p "$SR/Public/Commands" "$SR/Private/Commands" "$H/Python/tools"
echo '{}' > "$B/UnrealMCP.uplugin"
printf '#include "Commands/UnrealMCPUMGCommands.h"\n\tTSharedPtr<FUnrealMCPUMGCommands> UMGCommands;\n' > "$SR/Public/UnrealMCPBridge.h"
printf '#include "Commands/UnrealMCPProjectCommands.h"\n    UMGCommands = MakeShared<FUnrealMCPUMGCommands>();\n    UMGCommands.Reset();\n            {\n                ResultJson = UMGCommands->HandleCommand(CommandType, Params);\n            }\n            else\n' > "$SR/Private/UnrealMCPBridge.cpp"
printf '\t\tif (Target.bBuildEditor == true)\n' > "$SR/UnrealMCP.Build.cs"
printf 'from tools.umg_tools import register_umg_tools\nregister_umg_tools(mcp)  \n' > "$H/Python/unreal_mcp_server.py"
cp -r "$H" "$T/fixture-orig"
node tools/anim-dump/patch-host.mjs "$H" > out.txt; rc=$?
check "patcher patches 4 files and copies 3 on a fresh host" '[ "$rc" -eq 0 ] && [ "$(grep -c "	patched$" out.txt)" -eq 4 ] && [ "$(grep -c "	copied$" out.txt)" -eq 3 ]'
check "patcher inserted the dispatch branch after the UMG branch" 'grep -A1 "studio:anim-dump" "$SR/Private/UnrealMCPBridge.cpp" | grep -q "FUnrealMCPAnimDumpCommands::Handles"'
check "patcher registered the Python tools" 'grep -q "^register_anim_dump_tools(mcp)" "$H/Python/unreal_mcp_server.py"'
node tools/anim-dump/patch-host.mjs "$H" > out.txt
check "a second patch run changes nothing" '! grep -qv "	unchanged$" out.txt'
H2="$T/fixture-drift"; cp -r "$T/fixture-orig" "$H2"
sed -i.bak 's/UMGCommands.Reset();/UMGCommands = nullptr;/' "$H2/MCPGameProject/Plugins/UnrealMCP/Source/UnrealMCP/Private/UnrealMCPBridge.cpp"
cp -r "$H2" "$T/fixture-drift.bak"
node tools/anim-dump/patch-host.mjs "$H2" > out.txt 2>&1; rc=$?
check "patcher refuses a drifted host, names the anchor, writes nothing" '[ "$rc" -eq 1 ] && grep -q "anchor not found" out.txt && diff -r "$H2" "$T/fixture-drift.bak" >/dev/null'

$RUN remove blueprint-dump --yes </dev/null >/dev/null 2>&1
check "remove blueprint-dump disables it and keeps the folder" 'node -e "const p=JSON.parse(require(\"fs\").readFileSync(\"Game.uproject\",\"utf8\")).Plugins;process.exit(p.some(x=>x.Name===\"BlueprintDumpTool\"&&x.Enabled===false)?0:1)" && [ -d Plugins/BlueprintDumpTool ]'

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
