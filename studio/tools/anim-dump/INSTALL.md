# Installing the anim-dump MCP extension / 安装 anim-dump 扩展

Adds three read-only MCP tools — `dump_anim_bp`, `dump_blueprint`, `dump_chooser_table` — to
**chongdashu/unreal-mcp** (MIT; Python FastMCP server ↔ C++ `UnrealMCP` plugin over TCP
`127.0.0.1:55557`). Channel row: `anim-dump` in `<STUDIO>/docs/workflow-skill-map.md` § MCP channels.

> **Not built here.** The C++ was written against UE 5.4–5.8 APIs the vendored
> BlueprintDumpTool already compiles on (`ExportTextItem_Direct`, the 5.5 `FInstancedStruct`
> move), but no editor was available when it was written. Build it with `/ue-build` in the
> target project and run the smoke check in step 6 before an agent relies on it.

**Automatic:** `bash <STUDIO>/tools/mcp/setup-mcp.sh blueprint-dump` then `bash <STUDIO>/tools/mcp/setup-mcp.sh anim-dump`
(or `bash <STUDIO>/tools/mcp/install-studio-mcp.sh --with-anim-dump` for the whole set) does steps 1–5:
clones chongdashu/unreal-mcp at `4e5f00d` into `.studio-mcp/unreal-mcp` (gitignored; `--host-dir`
to move it), applies `<STUDIO>/tools/anim-dump/patch-host.mjs` (anchored, idempotent, refuses a drifted
upstream), copies the patched `UnrealMCP` plugin into the project and enables it, and writes the
`anim-dump` entry in DSH installer state (`$DSH_HOME/ue-studio-mcp-installer-state.json`). Each write is asked first; `--dry-run` shows the plan. Step 6 (build
and smoke check) is still yours. The manual steps below are what the script does.

Every step below changes files in **the user's project or their clone of unreal-mcp**: ask
first (`<STUDIO>/STUDIO.md` Collaboration Protocol), show the diff, then write.

## 1. Prerequisites

| Need | Why |
|---|---|
| A clone of `chongdashu/unreal-mcp` (`Python/` server + `MCPGameProject/Plugins/UnrealMCP`) | the host server and plugin; upstream targets UE 5.5+ (`EngineAssociation` 5.5) |
| `Plugins/UnrealMCP` copied into the project | upstream's own install step |
| `<STUDIO>/tools/unreal-plugins/BlueprintDumpTool` copied to `<project>/Plugins/BlueprintDumpTool` | `dump_anim_bp` / `dump_blueprint` drive its `DumpAnimBP` / `DumpBP` console commands |
| The **Chooser** plugin enabled (it is, in any project using Choosers or GASP) | `dump_chooser_table` looks up `/Script/Chooser.ChooserTable` at run time |
| Python 3.12+ and `uv` | upstream's server requirement |

## 2. C++ — copy the handler

```text
<STUDIO>/tools/anim-dump/mcp-extension/Cpp/UnrealMCPAnimDumpCommands.h   -> Plugins/UnrealMCP/Source/UnrealMCP/Public/Commands/
<STUDIO>/tools/anim-dump/mcp-extension/Cpp/UnrealMCPAnimDumpCommands.cpp -> Plugins/UnrealMCP/Source/UnrealMCP/Private/Commands/
```

## 3. C++ — three edits to the bridge

`Public/UnrealMCPBridge.h` — include and own the handler next to the others:

```cpp
#include "Commands/UnrealMCPAnimDumpCommands.h"
// ...in the class, beside ProjectCommands:
TSharedPtr<FUnrealMCPAnimDumpCommands> AnimDumpCommands;
```

`Private/UnrealMCPBridge.cpp` — construct, reset, dispatch:

```cpp
// constructor, beside ProjectCommands = MakeShared<...>():
AnimDumpCommands = MakeShared<FUnrealMCPAnimDumpCommands>();
// destructor, beside ProjectCommands.Reset():
AnimDumpCommands.Reset();
// ExecuteCommand, one more branch before the final `else` (unknown command):
else if (FUnrealMCPAnimDumpCommands::Handles(CommandType))
{
    ResultJson = AnimDumpCommands->HandleCommand(CommandType, Params);
}
```

The bridge already runs every command on the game thread (`AsyncTask(ENamedThreads::GameThread, …)`)
and wraps the handler's `{success, data}` in `{status, result}`; nothing else changes.

## 4. C++ — module dependencies

`UnrealMCP.Build.cs`, private dependencies — add what the handler includes:

```csharp
PrivateDependencyModuleNames.AddRange(new string[] { "Json" });   // already public upstream; harmless
// FInstancedStruct lives in CoreUObject from 5.5; before that it is the StructUtils plugin.
if (Target.Version.MajorVersion == 5 && Target.Version.MinorVersion < 5)
{
    PrivateDependencyModuleNames.Add("StructUtils");
}
```

On 5.4 also enable the `StructUtils` plugin in the `.uproject`. No Chooser or BlueprintDumpTool
module dependency is needed: both are reached at run time (class lookup, console command).

## 5. Python — register the tools

```text
<STUDIO>/tools/anim-dump/mcp-extension/Python/anim_dump_tools.py -> <unreal-mcp>/Python/tools/
```

`Python/unreal_mcp_server.py`, beside the other registrations:

```python
from tools.anim_dump_tools import register_anim_dump_tools
register_anim_dump_tools(mcp)
```

Generate a DSH stdio configuration entry locally (never commit local server configs;
see `<STUDIO>/tools/mcp/README.md`):

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --channels anim-dump --host-dir "<unreal-mcp>"
```

## 6. Smoke check (the gate)

With the editor open on the project:

1. `dump_anim_bp` on one AnimBP → `success: true`, `line_count` > 0, and the file
   `Saved/AnimBPDumps/<Name>_Dump.txt` exists. Compare a few transitions with the editor.
2. `dump_chooser_table` on one Chooser Table → `missing_properties` is empty on 5.4+ (a name
   there means the engine renamed a member: record it, do not paper over it), `row_count`
   equals the rows the editor shows, every column has a `row_value_property`.
3. `dump_anim_bp` on a path that does not exist → `success: false` with the "wrote no file"
   message (proves a stale file is never returned).

Record the result in `production/session-state/active.md`; until step 6 passes the channel is
**UNTESTED**, not working.

## Security

The UnrealMCP TCP server has **no authentication** and its other commands mutate the editor
(spawn/delete actors, edit Blueprints). Keep it on loopback, run one mutating client per
editor (Parallel Task Protocol rule 5), and stop the server when not in use. The three tools
added here only read.
