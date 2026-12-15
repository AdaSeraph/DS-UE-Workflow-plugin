# Sequencer in the editor — authoring camera moves, auditing, repairing, rendering

The main `SKILL.md` covers Sequencer **at runtime from C++** (players, bindings, events,
MRQ from code). This file covers **editor-side work on Level Sequence assets**: writing
camera moves, diagnosing "it renders black", frame boundaries, version breaks in the Python
API, repairing bindings, and Movie Render Queue renders — over MCP or the editor's Python API.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-sequencer`
> (+ `black-screen-causes.md`, `frame-boundaries.md`, `engine-version-matrix.md`,
> `red-lines.md`), Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream covers UE
> 5.0 → 5.8; its red lines come from a review by five senior Sequencer users (virtual
> production editor, game cinematics, indie dev, archviz, pipeline TD). Upstream drove the
> editor through its own plugin tools; the workflow is rewritten for Epic's MCP toolsets and
> the MovieScene Python API. Not re-verified here — the pinned engine wins on conflict.

## Stance: explain, then offer to do it

These pitfalls recur every few months for the same user. For every problem give three
things — **what it looks like, why it happens, where they click to fix it themselves** — and
only then "want me to change it?".

## The editor went away — stop, don't search

When any editor call reports no connected editor:

1. Say the editor probably crashed or was closed.
2. If a write just happened (a new sequence, a placed actor), warn that **unsaved level
   changes may be lost** — check them after reopening.
3. Do **not** scan the disk for projects: a lost connection is not a missing project, and the
   search lands on unrelated projects.
4. Do not try to restart an editor that is not running.

"The editor seems to have crashed — reopen it and I'll wait" beats ten tool calls.

## Driving it from this studio

| Job | Epic MCP (`ue5-mcp` §0) | MovieScene Python |
|---|---|---|
| Create a sequence, add cameras, write keys | `AnimationAssistantToolset`'s Sequencer tools (e.g. `SequencerTools.create_level_sequence`; read the rest with `describe_toolset`) | `AssetTools.create_asset(..., unreal.LevelSequence, unreal.LevelSequenceFactoryNew())`, `add_possessable` / spawnables, `binding.add_track(unreal.MovieScene3DTransformTrack)`, `section.get_all_channels()` → `channel.add_key(unreal.FrameNumber(f), value)` |
| Read what is inside | the toolset's read tools | `sequence.get_bindings()`, `binding.get_tracks()`, `track.get_sections()`, section ranges |
| Render | — | Movie Render Queue: `MoviePipelineQueueSubsystem` (queue a job, render with the PIE executor) |

Batch a whole camera move into one `ProgrammaticToolset.execute_tool_script` call when the
toolset writes one key at a time. **A script's own "success" line is not evidence** — read the
bindings / keys back afterwards (see the proxy trap below).

## Writing a camera move

Every move — orbit, dolly, follow, figure-of-eight, handheld shake, crane, spiral — is just
**a list of frames with a location and rotation**. You compute the trajectory; the
engine-side rules below are not taste:

1. Get the subject's location and bounds.
2. Compute each frame's location / rotation.
3. Write all keys in one batch, then read them back.

Do not hand the user a column of numbers to key by hand — you can write them.

**Engine facts when computing trajectories:**

- **Accumulate yaw / roll continuously; never wrap to −180..180.** 359° → 0° makes the camera
  whip a full turn backwards at the seam.
- **Uniform motion on `cubic` interpolation overshoots** (speeds up and slows down) — use
  `linear`; use `cubic` only for ease-in/out.
- **Equal-angle sampling of a circle is already constant-speed**; only spline paths need
  arc-length reparameterisation.
- **Playback range is half-open `[0, end)` — the last frame is not rendered.** For a seamless
  loop, key frame 0 (0°) and frame N (360°) and set the range to `[0, N)`; frame N exists only
  for interpolation.
- **One key per frame.** Key insertion does not deduplicate (`InsertKeyInternal` only inserts):
  two keys on one frame both stay, tangents are computed over zero time, and which one
  evaluates is undefined. To hold a shot, put the same value on two adjacent frames.
- A newly created CineCamera ships with physical depth of field and a manual focus distance of
  100 cm — a subject 5 m away is a blur. Disable focus or track the subject.

**Side effects to tell the user about:**

- A camera actor only survives an editor restart if **the level is saved**; there is no
  "save just this actor", so other unsaved changes in that level are saved too. Say so.
- Writing into a track that already has keys replaces them — report **how many keys were
  cleared**, or the user finds out next time they open Sequencer.
- Undo restores the editor state, but the sequence asset was already saved; after undoing,
  save again to make disk agree.

## Camera Cuts: don't flatten someone's edit

Adding or repairing a Camera Cut track by replacing all its sections with one full-length
section is only safe when the track is **empty**. If it has sections that don't cover the
range, they may be a multicam edit — flattening it to one camera cannot be undone. Report the
gaps, and rebuild only when the user confirms.

## Auditing before render — and saying what was not checked

Check, in this order, and report each with what / why / fix:

| # | Check | Symptom if failed |
|---|---|---|
| A1 | A Camera Cut track exists | whole clip black |
| A2 | Cut sections cover the whole playback range | black at head or tail |
| A3 | No gaps between cut sections (adjacent sections: previous `end` == next `start`, **no +1**) | single black frames mid-clip — nearly invisible on the timeline |
| A4 | Every binding resolves | red track "The object bound to this track is missing", or a track that silently does nothing |

**"Cannot resolve" ≠ "broken".** Actors in unloaded World Partition cells, a running PIE
session, or no editor world all make good bindings look unresolvable. Never send the user to
fix a binding that isn't broken, and if the resolution check could not run, say "binding
validity **not checked**" — not "no broken bindings".

**A passing audit does not prove a migration is complete.** Render-readiness says nothing
about whether outlines, overlays or material-slot parameters survived a style migration.
Compare source and target bindings track by track (inherited / adapted / missing / cannot
tell); "cannot tell" means the target binding isn't in the sequence and runtime logic may own
that state — call it neither missing nor inherited.

## "It renders black" / "Play does nothing" — every cause, in triage order

Ask in this order; do not skip:

1. Run the audit → A1–A4.
2. Pitch black or just very dark? Very dark → B4.
3. Is there a picture when playing in the editor? No → B1, B2.
4. Editor fine, only the render is black → B3, B4.
5. Only PIE doesn't play → B6.
6. Only wrong at cut points → A3, B7, B8, B9.
7. Not black but blurry → whole clip B5; first frames blurry then sharp → B9.

| # | Cause | Why | Where they click |
|---|---|---|---|
| A1 | no Camera Cut track | renderer doesn't know which camera | `+ Track` → Camera Cut Track → pick the CineCameraActor |
| A2 | cuts don't cover the range | uncovered frames have no camera | drag section ends to the playback range |
| A3 | gap between cuts | one-frame gap = one frame with no camera | butt sections end-to-start (half-open — no +1) |
| A4 | broken binding | possessables store a **path**: rename, move to another sublevel, delete & re-place, or *Save As* breaks them silently | Sequencer Actions (wrench) → Advanced → *Rebind Possessable References* (older: *Fix Actor References*); else right-click the track → *Assign Actor* |
| B1 | viewport not locked to Camera Cuts — the #1 cause of "Play does nothing" | camera switching only applies when locked | light up the camera icon on the Camera Cut track |
| B2 | no keyframes | moving an actor does not create keys | move to the frame, change the value, press the key button (S) |
| B3 | sublevel loading | lights only in Persistent, or a sublevel set to Blueprint loading, so they aren't loaded at render | Window → Levels → set needed sublevels *Always Loaded* |
| B4 | exposure not locked / Lumen not converged | auto-exposure adapts over time; TSR, Lumen and particles don't converge on frame one | Post Process Volume Metering Mode → Manual; renders: warm-up frames |
| B5 | CineCamera DOF blur | manual focus 100 cm default vs a subject at 500 cm | Focus Settings → Focus Method Disable or Tracking. **Keys on the timeline override the Details panel** — edit the key, not the panel |
| B6 | doesn't play in PIE | the level's Level Sequence Actor lacks *Auto Play* | select it → Details → Auto Play |
| B7 | dirty first frame of each cut | particles activate at shot start, cloth/physics need pre-roll | move Activate keys into pre-roll before the cut, or render warm-up frames — per shot |
| B8 | spawnable / possessable mixed | the same camera exists in both forms | unify. **`Convert to Spawnable` copies and deletes the level's original actor** — destructive for everyone working in that level; confirm first |
| B9 | blurry textures / LOD pop after a cut | texture streaming catches up over frames after the camera teleports; non-Nanite meshes switch LOD by screen size | render cvars `r.Streaming.FullyLoadUsedTextures=1`, `r.ForceLOD=0`, or MRQ Game Overrides (Texture Streaming Fully Load, Use LOD Zero) saved in a preset |

Two failure kinds: **asset references** (subsequences, animations, materials) survive a rename
through redirectors; **level-actor possessable bindings do not** — they only rebind. Tell them
apart before advising. On 5.4+ *Rebind Possessable References* has a regression
([UE-256345](https://issues.unrealengine.com/issue/UE-256345)): after saving and reopening,
component-track bindings can be lost (5.3 is unaffected) — check before saving.

## Repairing a broken binding — never guess the target

Rebinding is *Assign Actor* in code. The only hard part is **which actor**:

- Several actors with the same label → stop, list their paths, ask; never pick one at random.
- Several bindings with the same name → address the binding by GUID.
- Replacement actor not a subclass of the original → tracks that only exist on the old class
  stop working; tell the user which, and proceed only on their yes.
- Component bindings follow their parent actor's rebind when names match; list the ones that
  didn't.

If exactly one actor obviously matches (the deleted camera was just re-placed under the same
name), bind it without asking. Re-run the audit afterwards, and remind them to save the level
— unsaved, the binding breaks again on reopen. If the camera animation was generated in the
first place, rewriting it is usually faster than repairing it.

## Frame boundaries — never compute them from memory

| Context | Rule |
|---|---|
| Sequencer sections | start **inclusive**, end **exclusive** — `[start, end)` |
| Movie Render Queue | **excludes the last frame** — a 0–50 sequence renders 0–49 (50 frames) |
| AnimSequence | both ends inclusive |
| FBX-imported anim ranges | tail carries a little extra data so the last frame is included — **until trimmed, then exclusive again** |

A playhead exactly on the boundary between two sections shows the **later** section.

**Two time bases.** *Display rate* (24 / 25 / 30 fps) is what users see; *tick resolution*
(commonly 24000) is storage precision. Python calls that take a time unit **default to tick
resolution** — "frame 10" silently becomes 0.0004 s, an 800× error. Pass the display-rate unit
explicitly and quote display frames.

**Changing frame rates is dangerous.** A tick resolution that isn't an integer multiple of the
old one rounds section bounds and keys — silent data corruption with no undo outside a
snapshot. A display rate change (24 → 25) doesn't scale audio, baked animation or physics
uniformly. Only as a user-initiated, confirmed operation.

## Python API breaks across 5.0 – 5.8

| Change | Since | Effect |
|---|---|---|
| `get_master_tracks` → `get_tracks` | 5.2 | 5.0/5.1 use the old method names |
| `SequencerBindingProxy` → `MovieSceneBindingProxy` | deprecated 5.1, replaced 5.2 | old name kept but returns the parent class |
| `SequenceTimeUnit` → `MovieSceneTimeUnit` | 5.4 | time-unit arguments are spelled differently |
| Custom Binding refactor | 5.5 | **spawnable / possessable detection semantics changed** |
| adding spawnables moved to a subsystem and requires the sequence open in the editor | 5.6 | headless batch scripts break |

**Probe with `hasattr`, never branch on the version string** — studios run custom branches and
hotfixes. When a capability is missing, say so in full: "5.3 has no Dynamic Binding, so a broken
binding can only be rebound, not prevented; 5.4 adds it." Silent degradation is not acceptable.

| Capability | From |
|---|---|
| Dynamic Binding (resolve by logic, not path), Binding Tags | 5.4 |
| Motion Blending / Clip Matching | 5.6 (earlier: hand-filled Start Location Offset) |
| Animation Mixer | 5.8 |
| Epic's official MCP toolsets | 5.8 |

**The truthy-but-invalid proxy.** Some MovieScene calls return a proxy that is truthy yet
invalid — `find_binding_by_name` on a missing name gives `bool(x) == True` with
`is_valid() == False`. Using it as an existence check makes a whole batch of writes skip
silently while the script prints "success". Check `is_valid()`, and **read back with
`get_bindings()`** — the script's self-report doesn't count.

## When to script around a missing tool

- **The user's existing sequence:** don't modify it from Python by default. Say exactly which
  tracks you would touch and get a yes — the reason is that they can't roll a binary asset
  back, not that the route is forbidden.
- **A sequence you created for this task:** building bindings, tracks, sections and keys from
  Python is fine — upstream shipped a 268-binding piece this way. Two hard requirements: read
  everything back afterwards, and say which parts were hand-scripted without tool-side
  validation.

Never claim something was done that wasn't. If there's neither a tool nor a safe script, say
it's not done and give the menu path.

## Red lines — defaults the user can override

General rule: **structure** (which clip on which track at what time, bound to whom, referencing
what) may be touched; **content** (each frame's pose and values) only when the user names the
track. Each default yields to an explicit request once the concrete consequence has been said.

1. Don't touch tracks you weren't asked about — report, don't "tidy".
2. Don't change values or tangents on hand-keyed curves; skip Control Rig tracks unless named.
3. Don't delete — empty tracks may be placeholders. **`remove_invalid_bindings()` is a trap**:
   with unloaded WP actors or PIE running, good bindings look invalid and get wiped.
4. No side effects outside the sequence (post-process exposure, sublevel loading, project
   settings change every shot in the level) — say "this affects your whole level" first, and
   afterwards say what changed and how to revert it.
5. Convert to Spawnable / Possessable copies and deletes the level actor; on 5.4/5.5 the binding
   type semantics differ and it's hard to reverse — separate confirmation.
6. Don't rename — takes are identified by trailing numbers (renaming silently destroys take
   history), sequence names encode client rounds (`CAM_Living_R3_ClientA`), shot numbers leave
   gaps on purpose (0010 / 0020).
7. No creative judgement — cut points, shot length, pacing and framing are the director's. Execute
   "move this cut 2 frames later"; give an opinion when asked, with reasons.
8. Audio sync: report ("lip start is 3 frames behind the audio"), don't nudge — the offset may be
   deliberate.
9. Version control only on request; at most check whether the asset is locked by someone else.
   Level Sequences are binary — two people editing one means one loses their work.
10. Don't change frame rate / tick resolution (above).
11. Don't decide to render — it's an irreversible cost (hours of machine time, tens of GB). Render
    only when asked, after confirming format, quality, resolution and frame range.

**An approval without a picture or a diff is a blind signature.** Show what it will turn into,
not just tool names and parameters — after a few blind approvals the gate is dead.

## Rendering with Movie Render Queue

1. **Audit first and fix failures** — a black sequence renders black for three hours.
2. Confirm format, quality, resolution with the user; don't render twice to experiment.
3. Long sequences: a draft or a short frame range first. Draft warm-up is short, so first frames
   and cut frames may not have converged (exposure, TSR, Lumen) — judge them from a final-quality
   short range around the cut.
4. Report the output folder; if file count and frame count disagree, say so.
5. **Look at the frames before handing over:** the first frame plus the first frame of each cut
   (cut frame numbers = each cut section's start, matching the default `Sequence.FrameNumber` file
   naming, which does not start at 0). Check what a machine can judge — black frames, wrong
   camera, blur, a cut flashing the wrong shot; taste is the user's. EXR you can't open: say you
   didn't look.

MP4: render image frames and encode with FFmpeg (frames kept), or MRQ's own MP4 encoder on 5.6+
(no frames kept). Check FFmpeg exists **before** starting. The MRQ plugin
(`MovieRenderPipeline`) must be enabled (editor restart). While a PIE-executor render runs, other
editor tools are unavailable.
