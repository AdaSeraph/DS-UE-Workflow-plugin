# Unreal Engine — Version Reference

This studio is a **general-purpose Unreal Engine 5 studio**. The reference set in
this directory spans several engine versions; **the project picks one**. Until
`/setup-engine` runs, nothing is pinned and no version-specific claim applies.

| Field | Value |
|-------|-------|
| **Engine Version** | NOT PINNED — `/setup-engine` writes the project's version here |
| **Installed at pin time** | NOT DETERMINED — `/setup-engine` §3 probes the installed editor and records the result here. |
| **Reference coverage** | UE 5.3 → 5.8 (see *Coverage by version* below) |
| **Project Pinned** | — |
| **Last Docs Verified** | 2026-10-17 (release timeline and the *UE 5.8 changes* blocks, merged from upstream 1.2.0) · 2026-08-14 (5.8 source-verified snapshots) · 2026-07-01 (5.8 public notes) · 2026-02-13 (5.3 → 5.7) |
| **LLM Knowledge Cutoff** | May 2025 (training data covers Unreal up to ~5.3) |

## How to read this reference

1. **Resolve the pin**: `project.yaml` `engine.version` (set by `/setup-engine`),
   else the **Engine Version** row above. `NOT PINNED` → derive the version from
   the project's `*.uproject` / `Engine/Build/Build.version` before relying on
   any version-qualified claim, and say that you did.
2. **Apply spans up to the pin, never past it.** `breaking-changes.md`,
   `deprecated-apis.md`, `current-best-practices.md` and the `modules/` files are
   organised by version span (`## 5.7 → 5.8`). A section for a version newer than
   the pin describes an API the project's engine does not have.
3. **Source beats notes.** Entries tagged `source-verified` were read from engine
   headers; entries tagged `public notes only` were not. For anything post-cutoff,
   `/learn-engine-api learn <ENGINE> <plugin>` against the installed source wins.

## Coverage by version

| Version | Release | Risk | Coverage in this directory |
|---------|---------|------|----------------------------|
| 5.4 | Apr 2024 | HIGH | Public docs — Motion Matching production-ready, Choosers, Motion Design, PCG |
| 5.5 | Nov 2024 | HIGH | Public docs — MegaLights (introduced), animation authoring |
| 5.6 | Jun 2025 | MEDIUM | Public docs — performance, fixes |
| 5.7 | Nov 2025 | HIGH | Public docs — PCG and Substrate production-ready |
| 5.8 | Jun 2026 (hotfix 5.8.3, Sep 2026) | HIGH | Public notes (2026-07-01) and *UE 5.8 changes* blocks in each module/plugin file (2026-10-17), **plus source-verified snapshots**: `plugins/mover.md`, `plugins/animation-warping.md`, `gasp/`, read from the `5.8` branch @ `41cc5887dfbf` (`Build.version` 5.8.1). 5.8 is the last planned UE5 release. |
| 6.x | — | — | **Not covered.** Pinning UE6 means running `/setup-engine` to build a new span first. |

Release dates verified 2026-10-17 against Epic's release announcement threads:
5.4 (Apr 23, 2024) https://forums.unrealengine.com/t/unreal-engine-5-4-released/1817064,
5.5 (Nov 12, 2024) https://forums.unrealengine.com/t/unreal-engine-5-5-released/2117936,
5.6 (Jun 3, 2025) https://forums.unrealengine.com/t/unreal-engine-5-6-released/2538952,
5.7 (Nov 12, 2025) https://forums.unrealengine.com/t/unreal-engine-5-7-released/2673913,
5.8 (Jun 17, 2026) https://forums.unrealengine.com/t/unreal-engine-5-8-released/2729274.
Hotfixes 5.8.1 (Jul 28, 2026), 5.8.2 (Aug 25, 2026) and 5.8.3 (Sep 22, 2026):
https://forums.unrealengine.com/t/5-8-3-hotfix-released/2833315. 5.4 and 5.5 predate the
May 2025 cutoff but are not reliably covered by training data. 5.8's headline changes
(C++20 minimum, MegaLights and Iris production-ready, Lumen Lite, Mesh Terrain, Enhanced
Input unified with Common UI, the MCP Server plugin, WASAPI on Windows) are in
`breaking-changes.md`, `deprecated-apis.md` and the module files' *UE 5.8 changes* blocks.

## Knowledge Gap Warning

Versions 5.4 → 5.8 introduced changes the model does NOT know about. Always
cross-reference this directory before suggesting Unreal API calls.

## Installed-Version Gap Warning

The warning above covers the **model** knowing less than the pin. The reverse gap
is real too: `/setup-engine` §3 may pin a newer version than the editor installed
("pin the newer one and upgrade later"), and an agent citing this reference then
emits APIs that do not compile locally. **Check `Installed at pin time` before
trusting a version-qualified claim** — `NOT DETERMINED` means the gap is unknown,
not absent.

## Traps found while source-verifying

- **Development-branch builds are not releases.** A source build can report
  `Build.version` 5.8.1 while `git describe` sits thousands of commits past a
  preview tag; public 5.8.x docs may then disagree with the headers. The headers win.
- **Assets carry the version they were saved in.** Property names and tooltips
  extracted from a `.uasset` reflect the engine that saved it (Epic's Game
  Animation Sample mixes 5.4, 5.7 and Fortnite-branch assets), not the pinned API.
  Example: the `MaxCorrectionDegrees` tooltip says 90; the 5.8 header declares `= 180.f`.

## Verified Sources

- Official docs: https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-8-documentation?application_version=5.8
- UE 5.8 release notes: https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-8-release-notes?application_version=5.8
- UE 5.8 release thread: https://forums.unrealengine.com/t/unreal-engine-5-8-released/2729274
- UE 5.8.3 hotfix: https://forums.unrealengine.com/t/5-8-3-hotfix-released/2833315
- UE 5.7 release notes: https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-7-release-notes
- What's new in 5.7: https://dev.epicgames.com/documentation/en-us/unreal-engine/whats-new
- UE 5.7 announcement: https://www.unrealengine.com/en-US/news/unreal-engine-5-7-is-now-available
- UE 5.5 blog: https://www.unrealengine.com/en-US/blog/unreal-engine-5-5-is-now-available
- Migration guides: https://dev.epicgames.com/documentation/en-us/unreal-engine/upgrading-projects-to-newer-versions-of-unreal-engine
- Engine source: `https://github.com/EpicGames/UnrealEngine` (branch per version; needs an Epic-linked GitHub account)
- Engine source, `AdaSeraph/UnrealEngine5.8` @ `f45729c` (branch `release`, commit "5.8.4 release", 2026-10-20, `Build.version` 5.8.4), read on 2026-11-02 for the knowledge-distillation merge: UHT specifier tables, editor API headers, launch / net-driver files (`ue-knowledge-distillation-merge.md` §6a). A 5.8.4 release is not yet listed in the coverage table above; only this source tree attests it.
- Engine source, read from a UE 5.8.1 install on 2026-10-17: `Engine/Source/Programs/UnrealBuildTool/System/CppCompileEnvironment.cs` (C++ standard), `Engine/Source/Runtime/RenderCore/Private/RenderUtils.cpp` (Substrate defaults)
