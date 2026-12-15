# Diagnosing "it's slow" and auditing a project — method, proof, report

The main `SKILL.md` covers fixing gameplay-code hotspots once measured. This file is the
**measuring and proving** half: the professional diagnosis sequence (classify the thread →
confirm → narrow → fix → re-measure), measurement discipline, turning an inference into
before/after evidence on a copy of the level, and a project / level audit that ends in a
ranked, actionable report.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-project-audit`
> (+ `performance-diagnosis.md`, `experimental-verification.md`, `report-format.md`),
> Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream states its tools were verified
> against UE 5.5.4 and its methodology is sourced from Epic's docs ("Introduction to
> Performance Profiling and Configuration", "How to improve game thread CPU performance",
> "Common Memory and CPU Performance Considerations", "Virtual Shadow Maps"), AMD GPUOpen's
> Unreal Engine Performance Guide, StraySpark's "UE5 Performance Profiling 101" and Unreal
> Directive's DumpTicks tip. Upstream's own audit / trace tools are mapped below to console
> commands, Unreal Insights and Epic's MCP toolsets. Not re-verified here.

## Driving it from this studio

| Job | How |
|---|---|
| Console commands, cvars, `ShowFlag.*` | Epic `EditorAppToolset` (CVar query / execute), or `unreal.SystemLibrary.execute_console_command` |
| Frame stats over a time window (Frame / Game / Render / GPU / RHI) | CSV Profiler — `CsvProfile Start` … `CsvProfile Stop`, read the CSV under `Saved/Profiling/` (output folder and launch flags: `ue-testing-debugging`, profiling-commands reference) |
| Named timers per thread, hitch suspects, before/after comparison | Unreal Insights — `Trace.Start` / `Trace.Stop`, open the `.utrace` |
| Output-log text (`dumpticks`, `memreport`) | Epic `LogsToolset`, or `Saved/Logs/<Project>.log` |
| Asset sizes, tags, references | `AssetTools` dependency graph / asset registry (`unreal.AssetRegistryHelpers.get_asset_registry()`), the editor's Size Map |
| Hide / delete suspects on a copy, save-as | `ActorTools` / `SceneTools`, `EditorLevelLibrary` / `LevelEditorSubsystem` |

Every console change in this chain is a global, persistent write — announce the whole plan once
(what you will switch off, how long each sample takes, how you'll restore it) instead of asking
step by step without explanation.

## 1. Classify, narrow, fix, re-measure

Measurement before optimisation. The order is fixed:

1. **Classify** — which of game thread / render thread / GPU is the bottleneck.
2. **Narrow** — inside that thread, which system or pass. Coarse first (whole-category
   switches, §5), then bisect to objects (§7), then explain *why* from asset structure.
3. **Re-measure after the fix** — the next bottleneck is often in a completely different system;
   one diagnosis never digs everything out.

Another project's fix (cutting AI and traffic) is no template: if this project is render- or
GPU-bound, copying it does nothing.

## 2. Can these numbers be trusted? Measurement discipline

- **Measure the running game, not the editor viewport.** Enter PIE and wait ~20 s for streaming,
  spawning and shader compiles to finish; sample ~10 s.
- **Skip warm-up.** If the first sample is clearly worse than the second (single-digit fps, then
  normal), it hadn't warmed up — discard it, use the stable set, and say which one you dropped.
- **Measure each configuration at least twice.** The gap between the two is this machine's noise
  floor; a before/after delta inside it is "no visible difference", never "improved".
- **Alternate when deltas are small:** on, off, on, off — not on-on, off-off. Each PIE entry grows
  editor memory and other programs take GPU time; alternating spreads the drift over both sides.
- **Start from a clean state.** Cvars and `ShowFlag.*` survive across PIE sessions; one left
  changed contaminates everything after it. Confirm both runs have the same modified settings
  except the one you changed on purpose.
- **Read the average and p95.** The average is sustained cost; p95 is hitching. A change that
  lowers p95 but not the average cured stutter, not sustained load — report them separately.
- **A background editor throttles itself:** near-zero render-thread and GPU time with a single-digit
  frame rate means the viewport wasn't drawing. Bring the editor forward, enter PIE, sample again;
  never report that as a finding.
- **Editor numbers are not shipped numbers.** PIE includes editor overhead; use them for relative
  comparison, not "will it hold 60 fps".

## 3. Classify: which thread?

The thread whose time is closest to `FrameTime` is the bottleneck (`stat unit` continuously, i.e.
CSV Profiler percentiles):

- `GameThreadTime` ≈ FrameTime → game thread (Blueprint, Tick, AI, animation, physics logic).
- `RenderThreadTime` ≈ FrameTime → render thread (building render commands, material work, draw
  submission).
- `GPUTime` ≈ FrameTime → GPU (lighting, geometry, post-processing).

**Game and render threads sync at frame end.** Truly GPU-bound means game and render times are
close to each other and both well below GPU. If game ≈ render ≈ frame and GPU is lower, the render
thread is probably **waiting on the game thread** — suspect the game thread first; the render
number usually drops with it. Don't attack both at once.

Averages hide two cases: an `RHIThreadTime` column closest to FrameTime (platforms with a separate
RHI thread) means command submission — follow the render-thread branch; and balanced averages with
one column's p95 far above the rest mean the stutter lives there — users complaining of "一顿一顿"
rather than "always sluggish" are describing p95.

## 4. False positives that fool classification

- **GPU time pinned at one exact value** — likely the vsync cap, not a maxed-out GPU.
- **Every thread sitting at ~16.6 ms (60 fps)** — likely a frame-rate cap (`t.MaxFPS` or smoothing).

Suspect the limiter before analysing "why exactly this number".

## 5. Confirm, then subtract whole categories (render thread / GPU only)

**Resolution scaling confirms a GPU verdict:** `r.ScreenPercentage 150`, sample again — GPU time
clearly up → genuinely GPU-bound; barely changes → CPU-bound. `r.ScreenPercentage 50` barely
lowering frame time means the GPU cost is in resolution-independent work (geometry, shadows). Use
it when the verdict is doubtful or goes into a formal report, not every time.

**Category subtraction** cuts out the big block in minutes without touching an asset. One switch at
a time:

| Command | Switches off | Frame time drops clearly → |
|---|---|---|
| `ShowFlag.DynamicShadows 0` | dynamic shadows | shadows; split further by light type and caster class |
| `ShowFlag.StaticMeshes 0` | static meshes | geometry / draw calls |
| `ShowFlag.SkeletalMeshes 0` | characters | character rendering |
| `ShowFlag.InstancedFoliage 0` | Foliage-tool foliage | foliage |
| `ShowFlag.Translucency 0` | translucency | translucent overdraw |
| `ShowFlag.Particles 0` | particles | VFX |
| `ShowFlag.PostProcessing 0` | post-processing | the post chain |

- **Only for render-thread and GPU bottlenecks.** Hidden things still tick and simulate physics; a
  game-thread bottleneck won't show here (§6B).
- `ShowFlag.X` is a **global override**, not a viewport setting: `0` force off, `1` force on, `2`
  no override (the default). It applies in PIE and **does not reset when PIE ends** — restore to
  `2`, never to `1`. Cvars persist the same way. Record every original value and restore all of
  them at the end; report anything that failed to restore. Python-set values are on you.
- The output is a **direction**, not a fix. "Disabling dynamic shadows saved 40 ms" doesn't mean
  "turn off shadows" — split further (which lights, which casters) and explain why: a point light's
  shadow draws six faces per frame, and movable or WPO-animated foliage in its radius invalidates
  the shadow cache every frame.

## 6. Branches

**A. GPU-bound** — UE5 defaults that are often oversized for the scene:

- **Nanite overdraw** — stacked masked / translucent materials, especially dense foliage; dense
  small meshes *without* Nanite go through the old rasteriser and are the worst case.
- **Virtual Shadow Map coarse pages** — non-Nanite dynamic geometry degrades into wide, low-res
  shadow work and draw-call pressure (`ue-virtual-shadow-maps`).
- **Lumen at open-world strength in an interior** — steady GPU cost for little gain.
- **Expensive translucent shaders** — many samples and per-vertex normal blending on translucent
  surfaces; in one measured case switching Thin Translucent → Lit and turning off unneeded fog and
  ray-traced shadows more than doubled the frame rate.

**B. Game-thread-bound:**

- **Too many / too heavy ticks** — `dumpticks` lists every registered tick function. It prints
  **nothing to the console** — the list goes only to the output log (`Saved/Logs/<Project>.log`,
  from the heading "Tick Functions (All)"). Don't claim you have the list until you've read it.
- **Blueprint VM cost** — heavy logic, frequent Tick events, inefficient loops; show up as
  Blueprint / Kismet timers near the top of an Insights ranking.
- **Physics and collision over-enabled** — meshes that only need queries left on physics + query;
  high instance counts of meshes that probably don't need Simulate Physics.
- **GC spikes** — an isolated worst frame far above p95 (rather than sustained) suggests GC or a
  one-off load; pooling is the usual fix (main `SKILL.md` §2).

**C. Render-thread-bound** — usually draw calls: unbatched static meshes and dense small meshes
without Nanite, each its own submission. Rank level meshes by instance count, Nanite off first.

**What can't be read from here:** the on-screen `stat gpu` / `stat game` overlay and optimisation
view modes are a Slate overlay; a scene-capture screenshot never contains them. A full-window grab
might, but that is untested — if you can't read it clearly, say so rather than invent numbers.
Memory and asset-loading channels of Insights have no command-line export: the user opens the
`.utrace` in the Insights UI. `memreport -full` writes to `Saved/Profiling/MemReports/` and
describes the *editor*, which has far more loaded than the game. RenderDoc captures need the
RenderDoc plugin and an interactive GUI. Recommending the right external tool is a complete answer;
approximating its numbers is not. The Insights command-line export can come back empty
intermittently — say so and offer to capture again.

## 7. Turn an inference into evidence — experiment on a copy

"SM_Grass2 has 19,812 instances, Nanite off, 53% of triangles" is an **inference**. When the user
asks for the *real* cause, that is a request for evidence: remove the suspect, measure the delta.

**Never experiment on the original level.** Get the user's consent to the **whole plan** once
(which level is copied, which hypothesis, roughly how many rounds, what happens after); each
individual write still goes through its normal approval. Then:

```
0. note the original level's package path
1. save the level as a copy (e.g. under /Game/_PerfTests/) — you are now editing the copy
2. baseline: sample twice (noise floor)
3. pick a hypothesis (the biggest suspect from the structural clues)
4. isolate it (below)
5. re-sample under identical conditions (PIE or not, same camera / path)
6. delta of FrameTime / fps / GPU — beyond the noise floor? If not, toggle and alternate
7. confirmed → report; not → next hypothesis, or bisect
8. wrap up
```

- **Hide first** (reversible) — but hiding only measures **render cost**; hidden actors still tick
  and simulate. Verify the hide property resolves on **one** actor before broadcasting it to
  hundreds. **Delete** (on the copy) only when tick / physics cost is suspected.
- **PIE copies the level at start** — hiding or deleting while PIE runs doesn't reach the running
  session. Exit and re-enter PIE before re-sampling, or you measure the old scene and conclude
  "deleting it changed nothing".
- **Foliage-tool foliage** (`InstancedFoliageActor`) is often protected from bulk deletion; ask the
  user to lower that foliage type's density in the Foliage panel, then re-measure. Don't hunt for a
  way around a delete guard.
- **Bisect** only when several suspects are close in share: isolate half, measure; big recovery →
  culprit in that half, else in the other; halve again. Three or four rounds narrow dozens of
  suspects to one or two.
- **Wrap-up, all three:** reopen the original level (discarding the copy's test changes), ask
  whether to delete the test copies (don't decide for them either way), and state in the report
  that the experiment ran on a copy.
- Changing direction mid-experiment — tell the user; endless silent trial on one copy produces
  numbers nobody can trace.

## 8. Auditing a project or level — run first, then offer depth

Don't open by asking what to audit. Say where you are, run the three passes, report, then offer
to go deeper — a concrete finding is a better question.

1. **Where:** project, engine version, level, actor count — one line; numbers without a subject are
   unreadable a week later.
2. **Whole project by size** from asset-registry tags and file sizes (no asset loading — safe over
   all of `/Game`). Read the per-class split first ("textures are 68% of the project" decides where
   to look). Then by the question actually asked:
   - **"Why is the package so big"** — an unreferenced asset is usually not cooked (maps and
     always-cook directories aside): set unreferenced assets aside first, and say that assets loaded
     by path from code or config don't show as referenced.
   - **"Memory / VRAM is tight"** — rank by texture memory, not disk. Recommend `MaxTextureSize` or
     the texture group (LOD group) — source untouched, reversible — not a lower-resolution re-import.
3. **The open level by cost** — non-Nanite meshes by total triangles; lead with what **breaks
   gameplay** (a floor with no collision beats a frame-rate win), then frame-time costs. For the top
   rows check whether LODs exist and step down, and how many material sections each copy draws
   (copies × sections is what the CPU submits). **Nanite meshes are ranked separately** — their raw
   triangle count says little; point at their materials (masked, WPO, translucency) and overdraw.
4. **Then one thread at a time:** biggest asset → its Size Map (what it drags in); many high-poly
   non-Nanite meshes → project configuration; "slow right now" → a snapshot; stutter / "why" → a
   time-window capture and §1–6; render or GPU verdict → shadow-casting lights (movable, WPO and
   Nanite casters in each radius, max draw distance) as leads, not proof.

**Constraints:**

- **Never invent a threshold.** "High poly" is a project decision (mobile vs archviz). Ask, or state
  the number you chose and that you chose it.
- **Three sizes — never mix them:** disk size (compressed package, what ships; Nanite meshes and BC7
  textures expand well past it when loaded), resident memory estimate, and texture memory pulled in
  by a mesh. Always label which.
- **A missing tag is not zero.** Asset-registry tags are written on save; an asset last saved by an
  older engine may lack a triangle or Nanite tag. Absent = unknown; "0 triangles" inverts the
  conclusion.
- **Say what wasn't ranked** — lights, skeletal meshes, decals, Niagara: "plus 240 lights and 12
  skeletal meshes this ranking doesn't cover".
- **Exclude `/Engine/…` and `/Temp/…`** from a report about the user's assets.
- **Bound the output** — top rows you actually looked at, the total count, an offer to go deeper. A
  truncated listing gives lower bounds; label them.
- **Audits are read-only.** A sub-agent asked to review will "fix" what it finds unless it is
  read-only — upstream had three review sub-tasks move six actors and save the level despite being
  told not to touch anything.

## 9. Report format — conclusion first

Four parts, fixed order:

1. **One-sentence conclusion** — the single highest-value change.
   > `SM_Grass_Clump` is placed 4,200 times, contributes 63% of the triangles and has Nanite off —
   > change this one first; it beats everything else combined.
2. **Things that break gameplay** (if any) — before speed.
3. **Size by class** — one sentence, then the top rows in human units (MB, not bytes).
4. **The report's limits** — all three, every time: measured in the editor, not a packaged build;
   disk size is compressed and expands when loaded; what the ranking didn't cover.

Every recommendation must be executable:

| Don't write | Write |
|---|---|
| optimise the textures | `T_Terrain_Albedo` is 8192²; Max Texture Size 4096 saves ~31 MB, source untouched, reversible |
| too many triangles | `SM_Rock_01`: Nanite off, 150k tris × 80 copies, no LODs — enable Nanite or generate LODs |
| enable Nanite | these 6 meshes have Nanite off and each exceeds 50k tris (the threshold you gave) |
| `SM_Cliff` has the most triangles, reduce it | `SM_Cliff` has Nanite on — its triangle count isn't its cost; its material is Masked, look there |
| re-import `T_Rock_Normal` at 2048 | set its Max Texture Size to 2048 (or a lower-capped texture group) — reversible |
