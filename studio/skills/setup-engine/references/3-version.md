# /setup-engine — Section 3: Look Up Current Version

> Part of `/setup-engine`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## 3. Look Up Current Version

Once the setup inputs are known:

- If version was provided, use it
- If no version provided, use WebSearch to find the latest stable release:
  - Search: `"Unreal Engine latest stable version [current year]"`
  - Confirm with the user: "The latest stable Unreal Engine is [version]. Use this?"
- If a `*.uproject` already exists, its `EngineAssociation` is the project's
  current version — offer it first; a project is rarely re-pinned to a different
  engine version by accident.

### Check the chosen version against what is actually installed

A version found by web search is what exists, not what the developer has. Pinning
one they cannot run means every later instruction — build, test, smoke, the
engine reference docs — targets an engine that is not on the machine.

Probe for the engine (Bash), and treat failure as unknown, never as absent.
**Never start the editor to learn its version:** `UnrealEditor-Cmd` has no
`-version` flag (UE 5.8) — it opens the editor and runs until killed. Read the
engine's own files instead:

| Probe | Where |
|-------|-------|
| `Engine/Build/Build.version` (`MajorVersion` / `MinorVersion` / `PatchVersion`) | under the launcher install (`UE_<version>` folders under `C:/Program Files/Epic Games/` on Windows, `/Users/Shared/Epic Games/` on macOS) or a source build — elsewhere, ask where the engine was built or installed. The editor is not on `PATH` by default |
| `EngineAssociation` in `*.uproject` | the version the project itself was last opened with (a source build's is a GUID, which names no folder) |

Keep the engine folder the probe found (`<UE root>`): Section 5.5.1 writes it
into `commands.*` and `engine.path`.

### Probe the Lyra reference source

Every project starts on Lyra, and the studio writes Lyra's code from its own
template (`<STUDIO>/docs/lyra-source-resolution.md`). Epic's Lyra for the pinned
version is still the reference agents read when porting across versions. Find it
now, while the engine is in hand:

```bash
bash "$DSH_UE_STUDIO_ROOT/skills/lyra-bootstrap/lyra-source.sh" --pin <Major.Minor>
```

- **A source checkout** carries `Samples/Games/Lyra` (code and plugin source, no
  `Content/`), and the script finds it through `engine.path`, `UE_SOURCE_PATH` or
  `engine-path.local`.
- **A Launcher install** carries none. Ask once whether a source checkout of the
  same version is on disk (for example `D:\UE_5.8`). If one is, write its
  `Samples/Games/Lyra` path to `<STUDIO>/engine-reference/unreal/lyra-path.local`
  (gitignored) and re-run the script.
- **Nothing found** — `lyra_source: none` is a valid outcome, not a failure: the
  template alone is used. Report it, do not ask again.

Carry `lyra_source`, `lyra_version` and `template_matches_pin` into the Section 12
summary.

Then:
- **Match** — say so in one line and continue.
- **Mismatch** — state both versions and ask, offering three options: pin the
  installed version, pin the newer one and upgrade later, or pin the newer one
  deliberately. Record the answer; do not pick silently.
- **Not found / probe failed** — report `installed version NOT DETERMINED` and
  continue with the chosen version. Do **not** report this as "no engine
  installed": a probe that could not run has not established absence.

Whatever the outcome, write it into Section 7's `VERSION.md` as an
`Installed at pin time` row, so a later reader can tell a deliberate
version-ahead pin from an accident.

---
