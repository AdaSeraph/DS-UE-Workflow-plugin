# In-editor diagnostics — console, Python, crash reports, local cache, plugins

The privileged escape hatches an agent uses inside a running editor, and how to read what they
return without over-claiming: console commands and where their output really goes, editor Python,
crash reports, the local ZenServer cache, and enabling or disabling plugins.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-system-diagnostics`,
> Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream states it was verified against UE
> 5.5.4. Upstream's own console / Python / crash / Zen / plugin tools are mapped here to Epic's MCP
> toolsets and plain editor facilities. Not re-verified here — the pinned engine wins on conflict.

## Driving it from this studio

| Job | Epic MCP (`ue5-mcp` §0) | Otherwise |
|---|---|---|
| Console command / cvar query | `EditorAppToolset` CVar tools | `unreal.SystemLibrary.execute_console_command`, the editor console |
| Read the output log | `LogsToolset` | `Saved/Logs/<Project>.log` |
| Run Python | `ProgrammaticToolset.execute_tool_script` | editor Python console, `-ExecutePythonScript=` |
| Enable / disable plugins | `PluginToolset` | edit `<UPROJECT>`'s `Plugins` array |
| Config values | `ConfigSettingsToolset` | the project's `Config/Default*.ini` |

Console commands, Python and plugin changes are the highest-privilege writes in the set — give each
the approval the change it makes would need, and say what it will do ("count static meshes over
100k triangles" is reviewable; "run a diagnostic script" is not).

## Console commands — where the output actually goes

- **Overlay commands print nothing.** `stat unit`, `stat fps` only draw on screen; an empty result is
  normal, not a failure.
- **Some commands write only to the output log** (`dumpticks`, `memreport`) — that is
  `Saved/Logs/<Project>.log` (or `LogsToolset`). It is **not** the Message Log window, which holds
  Blueprint compile errors, map check and PIE runtime errors, and never receives console output.
- **World context:** while PIE runs, world-acting commands (`dumpticks`, object queries) act on the
  **game world**; otherwise on the editor world. PIE duplicates the level, so the actors differ: run
  during PIE to inspect the game, after PIE to inspect the level asset. Cvars (`r.*`, `ShowFlag.*`)
  are global either way.
- **A cvar stays set for the whole editor session, PIE included,** until changed back. Query it by
  name with no value to confirm a change took. Record originals and restore every value you changed
  before finishing (`ShowFlag.*` back to `2`, "no override").
- **Prefer a cvar to a config write for experiments:** the cvar is gone on restart; the config write
  goes into the project.

## Editor Python

Python runs inside the editor with the full `unreal` module — anything the dedicated tools can't do,
reading and writing alike.

- Return what you need: `print()` for text, and aggregate inside the script (counts, top-N) rather
  than printing a row per asset — long output gets truncated.
- Errors come back as the real Python message — read it and fix the script; don't re-run it
  unchanged.
- **Bulk changes run twice:** a read-only pass that prints what would change and how many, then the
  real one, then read the changed values back.
- **Don't delete, rename or move assets from a Python loop** — dedicated asset tools check referencers
  and fix up redirectors; a script skips that, and looping `delete_asset` garbage-collects per asset
  and can lock the editor.
- **"Can do anything" is capability, not permission.** If a dedicated tool exists, use it; don't use
  Python to quietly do what a skill advises against by default (e.g. modifying a user's existing
  Level Sequence). Skills state defaults, not vetoes: when the user explicitly asks, state the
  concrete risk once, get a clear yes, then script it. An approval prompt alone is not that yes.

## Performance numbers need their context

An editor window in the background throttles itself hard — upstream measured 4.8 fps with render
thread and GPU both at zero. That is an editor not drawing, not a performance problem: bring it
forward, enter PIE, sample again. Even a clean sample is the editor, not a packaged build — say so.
Method: `ue-performance-optimization`'s diagnosis reference.

## Crashes — count reports, don't infer from their presence

Crash reports live in `Saved/Crashes/`. Ensures, stalls and killed processes are written to the
same folder while the editor stays alive — they are **non-fatal**; mention them if relevant, never
analyse them as a crash. No report folder = nothing crashed; tail lines from the current log are
context, not a crash. A `GPUCrash` call stack only shows where the CPU submitted work — don't explain
the crash from it.

**Reading one:**

1. **Type, from the first line.** `EXCEPTION_ACCESS_VIOLATION reading address 0x0000000000000000`, or
   a small address such as `0x…0010`, is a null pointer (the small number is a member offset). A
   garbage-looking address is freed memory — a classic cause is a `UObject*` member without
   `UPROPERTY()`, invisible to garbage collection. `Assertion failed:` is a `check()`: the expression,
   file and line say what was violated. `EXCEPTION_STACK_OVERFLOW` is runaway recursion — look for
   repeating frames.
2. **First frame in the project's own code** — walk down past engine frames to the first frame in a
   project module or under `Source/`. That is usually where the fix goes; read that file and line.
3. **No symbols, no guessing.** Every frame `UnknownFunction` means debug symbols are missing — don't
   infer a cause from a DLL name. Locally built project modules have symbols; for engine frames on a
   launcher install the user adds "Editor symbols for debugging" to the engine.
4. **The cause is often before the crash** — an asset that failed to load seconds earlier, a missing
   reference warning. Read further back in the log copy **inside the crash folder** (that is the
   session that crashed); `Saved/Logs/<Project>.log` is the new session once the editor restarted and
   says nothing about the crash.

**Fixing:** reproduce → narrow → fix → reproduce.

- Reproduce first (PIE with the user's steps, an automation test, or their own steps). If you can't
  make it happen, any fix is unverified — say so.
- Narrow with several log points on the suspected path in one run, not one per run.
- Fix the cause: a null check at the crash site without knowing why the pointer is null only moves
  the bug somewhere quieter.
- Run the same steps again; the earlier error lines must be gone. That is the proof — a clean compile
  is not.

## Local cache — ask ZenServer, not the file system

ZenServer is the engine's local derived-data cache service (default `127.0.0.1:8558`); its own HTTP
interface reports hit ratio, cache and CAS disk usage, and which projects it holds data for. Use it
when shaders keep recompiling, loading is slow, or the system drive fills up — read-only.

- Hit / miss counts are **since ZenServer last started**, not all time; a tiny sample supports no
  conclusion.
- A low ratio right after an engine upgrade, a cache wipe or a project's first open is expected.
- Data for a `.uproject` that no longer exists is probably unused — offer that as a fact, not as a
  cleanup you'll do; clearing cache means recompiling shaders next time, and that's the user's call.
- ZenServer starts and stops with the editor. Unreachable → the editor is closed, the project doesn't
  use Zen for its local cache, or the port changed. **Don't walk `Zen/Data` on disk instead** — the
  CAS folder holds so many small files a walk takes minutes.

## Plugins

- Enabling or disabling rewrites `<UPROJECT>`; it takes effect only after an **editor restart** — tell
  the user. Enabling a plugin the user didn't ask for is not a fix; propose it.
- **Read the `.uproject` back before claiming success.** Upstream once reported "Plugin enabled.
  Restart required." while the entry was never written, and the user restarted twice for nothing. A
  failed write means the plugin is still in its old state — never tell them to restart after one.
- **Before disabling one, find who depends on it:** search the project's `*.Build.cs`, `*.uplugin` and
  `.uproject` for its name. Assets built on its classes stop loading too, and nothing lists those —
  state that risk first. After the restart, confirm the plugin's state.
