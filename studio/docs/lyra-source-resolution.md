# Lyra Source Resolution

Every project starts on Lyra (`<STUDIO>/docs/code-pipeline.md` § Lyra baseline). This document
says where the Lyra **code** in a project comes from, and where the Lyra **reference** that
agents read comes from. Read it on demand; `/lyra-bootstrap`, `/setup-engine` § 3 and § 7.5,
`unreal-specialist` and the ★ skills cite it.

## Two roles, two sources

| Role | Source | Why |
|---|---|---|
| **Code written into the project** — the 11 framework plugins and the Lyra core | Always the studio template, `<STUDIO>/skills/lyra-bootstrap/templates/` | Nothing to download, the same code in every project, no Epic source in this repo. The framework plugins come from the template even when Epic's Lyra is on disk (user decision, 2026-10-20) |
| **Reference** — how Lyra does something in the pinned engine version | `<LYRA>`, resolved by the ladder below. Read, never copied | Ports template code across a version gap; resolves the `Source/LyraGame/...` paths the ★ skills cite; informs story plans |

A project created from the Lyra Starter Game (route A) is the exception: its `LyraGame` module and
plugins are Epic's, and the template is not rendered into it.

## The ladder: `<LYRA>`

First valid candidate wins. A candidate is valid when `<dir>/Source/LyraGame/LyraGame.Build.cs`
exists.

1. `--lyra <dir>` or the `LYRA_SOURCE_PATH` environment variable.
2. `<STUDIO>/engine-reference/unreal/lyra-path.local`: one path, gitignored, written by `/setup-engine`
   § 3 when the user names a Lyra source.
3. The engine source: `UE_SOURCE_PATH`, else `<STUDIO>/engine-reference/unreal/engine-path.local`,
   then `/Samples/Games/Lyra` under it.
4. `engine.path` in `project.yaml`, then `/Samples/Games/Lyra` under it.

The version of `<LYRA>` is the `Build.version` of the engine tree it sits in, else the sample
`.uproject`'s `EngineAssociation`.

```bash
bash "$DSH_UE_STUDIO_ROOT/skills/lyra-bootstrap/lyra-source.sh"
```

It prints every candidate and `lyra_source`, `lyra_version`, `pin`, `lyra_matches_pin`,
`template_version` and `template_matches_pin`. These are observations: the skill reading them
decides what they mean.

**What is on disk where.**

- **A source checkout of the engine** (`git clone` of `EpicGames/UnrealEngine`, e.g. `D:\UE_5.8`)
  carries `Samples/Games/Lyra` with the C++ source, config and plugin source of that version. It
  has no `Content/`, which is a separate download, and the studio does not need it.
- **A Launcher install** (`…/Epic Games/UE_5.x`) carries no `Samples/Games/Lyra`.

So a Launcher user resolves `<LYRA>` only through steps 1–3: name a source checkout of the same
version. Otherwise `lyra_source: none`, and the template alone is used.

## Version gap

`template_version` is the engine the template targets; the pin is the project's engine.

| `template_matches_pin` | `lyra_matches_pin` | What `/lyra-bootstrap` does | Plan §4 sourcing label |
|---|---|---|---|
| yes | any | Render, build gate per stage | `template <ver>` |
| no | yes | Render, build gate. For every file that fails to build or that the lead flags, `unreal-specialist` reads its counterpart (`lyra-source.sh counterparts --lyra <LYRA>`) and ports the version change | `template <ver> + Lyra <ver> reference` |
| no | no / unknown | Render, build gate, `/learn-engine-api fix` against the engine headers | `template <ver> — NOT SOURCEABLE: Lyra <pin> idioms` |
| unknown (no pin) | — | Stop: `/setup-engine` first | — |

The third row is reported in the bootstrap output and the class map. It does not block on its
own: a green build and an observed boot check prove the code works on the pinned engine. What it
cannot prove is that the code matches how Lyra writes the same thing in that version.

Measured example: from Lyra 5.8.4 to 6.0, 64 files in `LyraGame` differ, mostly logging macros
(`UE_LOG(…, TEXT("%s"))` → `UE_LOGF(…, "%ls")`), plus 14 files across the framework plugins.
Lyra 5.8.3 and 5.8.4 are identical.

## Lyra's plugins (5.8 `Samples/Games/Lyra/Plugins/`, 20 entries)

| Category | Plugins | Handling |
|---|---|---|
| **Framework plugins (code)** | ModularGameplayActors, GameplayMessageRouter, AsyncMixin, GameSubtitles, PocketWorlds, CommonUser, CommonGame, UIExtension, CommonLoadingScreen, CommonStartupLoadingScreen, GameSettings | Template, all 11, written by `/lyra-bootstrap` stages 1–2 under their Lyra names |
| Sample GameFeature plugins | ShooterCore, ShooterExplorer, ShooterMaps, ShooterTests, TopDownArena | Not copied: they are Lyra's sample game. The project creates its own first GameFeature plugin, `<Prefix>Core`, in the editor (Phase 5 checklist) |
| Content-only plugins | LyraExampleContent, GreenRoom, RedRoom | Not copied: no code |
| Editor tool | LyraExtTool | Not copied: Lyra-specific |

What the minimal plugins leave out, and which story adds it: `templates/README.md` § Minimal
versus Lyra.

**Engine plugins.** Stage 0 enables the five the core needs: GameplayAbilities, GameFeatures,
ModularGameplay, EnhancedInput, CommonUI. Lyra's `.uproject` enables many more (ReplicationGraph,
Niagara, MetaSound, online services…). A story enables one when it needs it.

## Licensing

Epic's Lyra source is engine code under the Unreal Engine EULA. Licensees may use it in their
projects, but may not publish it outside the channels the EULA allows.

- **This repository never contains Lyra source.** The template is studio-written. `/studio-doctor`
  fails on an Epic copyright header under `templates/`.
- **Reading `<LYRA>` is fine.** Copying a file out of `<LYRA>` into the template is not.
- **A route-A project** (Lyra Starter Game) contains Epic's code in its own repository, and the
  restriction applies there.
