# Scene work over MCP — placing actors, framing and reading the viewport, levels, config

Engine-level rules for the commonest editor automation: putting actors into the open level and
moving them, filing them in the Outliner, pointing the camera and judging screenshots, sublevels
that show in the editor but not in the game, and project config. Server-agnostic like the rest of
this manual; the tool column names Epic's toolsets (§0) — confirm exact names with
`describe_toolset`.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-actor-placement`,
> `ue-level-organize` and `ue-editor-inspection`, Apache-2.0, commit `dc7d643`, merged 2026-10-21.
> Upstream states each was verified against UE 5.5.4 through its own editor plugin; the tool-bound
> steps are rewritten here for Epic's toolsets and editor Python, and the measured incidents are
> kept as evidence. Not re-verified here.

| Job | Epic toolset | Editor Python |
|---|---|---|
| spawn, transform, query, delete actors; Outliner folders | `ActorTools`, `SceneTools` | `EditorActorSubsystem`, `actor.set_folder_path` |
| what the user has selected; camera; screenshots; PIE | `EditorAppToolset` | `EditorActorSubsystem.get_selected_level_actors`, `UnrealEditorSubsystem` |
| any property on an actor / component / CDO | `ObjectTools` (`get_properties` needs explicit names; `set_properties` takes `values`) | `get_editor_property` / `set_editor_property` |
| config | `ConfigSettingsToolset` | the project's `Config/Default*.ini` |

## Units: every length is centimetres

**1 m = 100.** A 13 m building is `1300`. `scale` is a multiplier and rotation is degrees — neither
converts. Any number that came from Blender, a reference image, a floor plan or your own reasoning
about size is **in metres and must be multiplied by 100**. Nothing enforces it: skip the step and
every call returns success while the scene is 100× too small, piled up near the origin.

Measured upstream: 23 assets and 72 actors laid out in metres; several rounds of "verification"
passed because they compared read-back against what was written. **Self-consistency cannot detect a
unit error** — both sides are wrong the same way. Use an external reference:

1. Before laying anything out, spawn the engine's basic cube (`/Engine/BasicShapes/Cube.Cube`) at
   the origin with default scale and read its bounds back: **100 × 100 × 100**. That pins the unit.
2. After a bulk placement, compute the span of what you placed **in metres** and compare it with the
   scene you meant. A city block spanning 0.4 m is not a rounding error.
3. Two orders of magnitude off → multiply every placed location by 100 in one pass, not actor by
   actor.

**When the user says it looks wrong, believe them and suspect the coordinate system first.** "The
transforms read back correctly" is no rebuttal to "everything is tiny and stacked up" — both can be
true. Check the span in metres, or ask for their screenshot, before any other theory.

## Selecting the right actors

- **Demonstratives ("这个"、"我选中的"、"this one") mean the current selection** — viewport and
  Outliner share one selection set. Read it; don't guess from context. Nothing selected is an
  answer: say so and ask, don't pick a plausible actor yourself.
- Selection and focus are readable; **whatever is merely under the cursor** (a button, a Details row)
  is not — ask for a screenshot.
- **Match on the label, not the internal object name.** The label is what the Outliner shows
  (`get_actor_label()`); an actor spawned as `UACube` may live at `…PersistentLevel.UACube_1`. When
  unsure, filter by a name pattern instead of guessing exact labels.
- **Names that matched nothing must be reported.** Seven names, six exist: operating on six and
  saying "done" leaves the seventh undeleted / unframed. Read the miss back to the user.
- **One operation applies to everything the selector matched.** Run the same query first and tell the
  user the count before mutating.

## Spawning and modular kits

- Spawn many actors in batches, not one call per actor. Give a `StaticMeshActor` a real mesh — one
  with no mesh is invisible, and later material operations silently skip it.
- **Read the pivot before computing a coordinate.** Pivot conventions differ even inside one asset
  pack: floors are often pivoted at a corner extending to +X/+Y, walls and ceilings centred. Assume
  "centred" for all and you get a ceiling hovering outside the walls and a door lying flat (upstream
  spent eight extra round-trips reverse-engineering that). The spawn location lands the **origin**:
  a mesh flush at −Z sits on the floor at `z = 0`, a centred one needs `z = height / 2`. Get it from
  the mesh's bounds in asset space, or after spawning from world bounds:
  `pivot_offset = location − bounds_min`.
- **Rows (a street, a fence, a shelf): lay them out from measured bounds, never `x += width + gap`
  from pivots** — that arithmetic is right for half a kit and silently wrong for the other half. Push
  each object's measured `min` edge to a cursor, advance by its real extent plus the edge-to-edge gap,
  and align a second axis to a line (flush with a road or wall).
- Don't fly the user's camera to measure something — it changes their view and selection for a number
  the bounds already give you.

## Reading the scene back

- **After any bulk change read the transforms back** — a success return doesn't prove actors moved.
  A query that matches nothing returns an empty result, not an error: a clean existence check.
- `GetActorBounds` gives origin + **half-extent**; the full size is twice the extent. Know which one
  a tool returns before doubling anything (upstream's tool returned the full size, and doubling it
  produced objects twice too big).
- A Blueprint instance's class (`BP_Door_C`) is a class name, not an asset path — resolve the
  Blueprint asset from the class, don't search the Content Browser for a look-alike name.
- **Reading one property "from the actor" returns the first component that has it.** An actor with
  two meshes (an old hidden driver, a new visible one) gives the wrong answer half the time — read
  per component: the material each slot actually renders, overlay material, Custom Depth / stencil,
  visibility, mesh, anim blueprint.

## Putting things on the ground

Trace straight down from the bottom of the actor's bounds and land that bottom on the first hit
(`WorldStatic`, then `Visibility`). **A miss leaves the actor where it was** — usually the ground
mesh has no collision; check the result, don't assume. **The top of a bounding box is not the walkable
surface:** a road whose bounds top is +36 is walked at z ≈ 0 (kerbs and signage inflate the box). If
the trace misses, use `bounds_min.z` of a prop visibly resting on the ground.

## Anything game logic moves must be Movable

A door, a lift, a bobbing pickup: if logic moves it at runtime its root component must be `Movable`.
A `Static` one simply doesn't move — no failure, only a "has to be 'Movable'" warning in the **PIE**
Message Log. Basic-shape spawns are `StaticMeshActor`s, which start `Static`. Set it on the placed
actor, or on the Blueprint's moving component (fixes every instance that hasn't overridden it), read
it back, and after the playtest confirm no Movable warning. Change only what moves — baked lighting
applies to `Static` only. (Lumen GI needs Movable *lights* — §5.1.)

## Rotation: don't compute signs in your head

`{pitch, yaw, roll}` in degrees; local **+X is "front"** — lights, cameras and scene captures shoot
along +X.

- **Pitch positive is nose-up.** A directional light shining down needs **negative** pitch: dusk
  −5…−15, noon −60…−90. `pitch +30` lights the scene from underground and the frame goes grey.
- **Yaw:** 0 faces +X, 90 faces +Y, 180 faces −X, −90 faces −Y.
- **Roll:** positive tilts right; meaningless on a directional light (leave 0); a plane or fog card
  uses ±90 to stand upright.
- **`unreal.Rotator`'s positional arguments are `(roll, pitch, yaw)`** (it follows `MakeRotator`), not
  `(pitch, yaw, roll)`. `unreal.Rotator(0, 90, 0)` is pitch 90: a 5 m wall lies flat, the camera
  stares at the sky, and nothing errors. **Always use keywords:** `unreal.Rotator(roll=0, pitch=0,
  yaw=90)`.

Measured upstream: a sun set to `(pitch 30, yaw 180, roll −135)` cost several rounds of "the scene
looks washed out" spent on fog and exposure before the user pointed out the light aimed upwards —
every call returned success. After setting a rotation, **translate the engine's read-back into words**
("sun elevation 8°, shining towards +X") and check it against intent; a directional light pointing
upwards is a defect.

## Which way does a character's face point?

The actor's rotation says where the actor's **+X** points, not where the mesh's face points — a
skeletal mesh can be authored facing +X, +Y or anything else, which is why a character "crab walks"
while every number looks right. Derive the facing from the reference skeleton's left/right pair
(e.g. `foot_l` / `foot_r`): the forward is perpendicular to that axis. Then
`actor yaw = intended travel direction − facing offset`. Screenshots are a poor check (T-pose in the
viewport, animated pose in game, a face of a few grey pixels).

Put the compensation on the **actor rotation**, as an editable variable. Not on the root component:
`AActor::SetActorRotation` is `RootComponent->MoveComponent(...)` — one storage slot — so movement
logic or a movement component overwrites it while the graph still compiles clean. A non-root mesh
component offset works but has no runtime read-back.

## Deleting actors

Irreversible: name what will go, by label and count, before calling. Check what references the target
first — the Level Blueprint and other actors' properties (the switch that opens this door, the camera
following it) — and say what would break; Level Sequence bindings and references from outside the
level are separate checks. In PIE nothing is checked. Afterwards query the same selector (empty is
success); if something might have referenced it, playtest and look for "Accessed None".

## Tidying the World Outliner

Filing actors into Outliner folders (`set_folder_path`) changes organisation only — nothing moves,
nothing breaks. Still:

1. List what is in the level, grouped by class.
2. Propose the folder structure with counts ("12 lights → Lighting, 240 static meshes → Props/…") and
   wait for agreement — an invented scheme applied silently is an Outliner the user didn't design.
3. Apply, then **compare the number filed with the number announced** — a filter meant to catch 12
   rocks that caught 400 actors otherwise looks like success. Class matching is often by substring
   (`Light` also takes `DirectionalLight`, `SkyLight`).

In **World Partition / One File Per Actor** levels every actor is its own file: filing 400 actors
dirties 400 files, and under source control the user checks them all out. Say the file count first.

## Screenshots — what the picture can and cannot prove

- **A success return proves the call went through, not that the scene looks right.** Capture, look,
  describe what you actually see; if it doesn't match the ask, say so before moving on.
- **Scene render vs window grab.** A scene capture works with the editor minimised but contains
  nothing else — no panels, no dialogs, **no UMG** (a HUD is a layer drawn on top). For anything the
  user sees on screen — an error popup, a panel value, a HUD in PIE — grab the window, and check which
  window you got (a modal dialog wins; a floating asset editor counts).
- **While PIE runs, captures follow the game world** from the player's view; check which world you got
  before drawing a runtime conclusion.
- **One frame contains no time.** Whether something moved, opened, spawned and vanished, or when the
  screen went black cannot be read from one end-of-run image — sample several frames across the run
  (or around the event). Small cells show placement and movement, not material detail or text.
- **An empty or black frame usually means the camera isn't looking at the change** — never report
  failure from it. Frame the target first (select + focus, like pressing F); to see part of a thing
  (a trunk under a canopy), frame that region at a level angle. Before shooting check: camera on
  target, nothing occluding (a clear trace doesn't prove visibility — foliage often has no collision),
  the camera has stopped moving, the target isn't hidden in editor, and the framing distance isn't
  inflated by a huge invisible component (trigger volume, landscape). Focusing replaces the user's
  selection and view — use it to verify or show, not reflexively.
- **Brightness is only as trustworthy as the exposure lock.** Manual exposure (an unbound Post Process
  Volume with Metering Mode Manual): capture, viewport and game agree — judge brightness from it.
  Locked only in the editor viewport: true in the editor, not in PIE or builds. Auto exposure: no
  brightness baseline — lock exposure, then tune Exposure Compensation. **Never close a lighting issue
  as "screenshot bias"** — upstream had a level artist tune lights for four rounds while it blamed the
  capture; the user's viewport was just as washed out. Position, material colour, whether a light is
  on, shadow direction and composition are reliable regardless of exposure.
- **Measure, don't grade your own scene.** For lighting and overall look, compute from the saved image:
  brightness mean and 5 / 50 / 95 percentiles, clipped-white and crushed-black share, per-third
  brightness / chroma / warm-cool, dominant colours, a three-tone value study. Clipping and a spread
  too narrow for depth are defects in any style; compare the same camera before and after, not against
  a rule.

## "Looks right in the editor, wrong in the game" — check the levels first

Sublevels have **two independent switches** — visible in the editor, loaded in the game — with
different defaults, so a sublevel perfect in the viewport and never loaded at runtime is an ordinary
state. Backdrops, floors, lighting rigs and post-process volumes are often one sublevel; when it
doesn't load, the game is black or flat with a clean log.

- **Look here before materials, `bHidden` or construction scripts** — the usual first guesses, usually
  wrong for this symptom (upstream spent most of a session eliminating all three).
- *Not loaded* needs the streaming method fixed (e.g. Always Loaded); *loaded but hidden* needs "should
  be visible" — changing the streaming method does nothing for the second.
- Changing the streaming method is **not undoable** with Ctrl+Z (revert by setting the original value
  and reading back); load the level first if it isn't; streaming settings live in the persistent level
  — save it.
- World Partition levels have no sublevels in this sense; what loads depends on distance and data
  layers, and runtime cells exist only in the game world.

## Project information and config

- Read the project's shape (engine version, current level, Lumen / Nanite state, modules, enabled
  plugins, target platforms) instead of guessing. A plugin inventory needs disabled plugins too.
- Config is addressed by **config name** (`Engine`, `Game`, `Editor`, `EditorPerProjectUserSettings`),
  section and key — e.g. `Engine`, `/Script/Engine.RendererSettings`, `r.Nanite.ProjectEnabled`.
- **An empty value means the key isn't written in that ini** — usually the engine default applies, not
  "off". Don't report "Nanite is disabled" from an empty string; confirm another way.
- Config writes go into `Config/Default*.ini` (except per-user settings) — every level, every teammate,
  the packaged game. **Try a cvar live first** (set, look, put back — nothing touches disk; startup-only
  cvars can't be tried this way), read the current value so you can restore it, and remember most
  renderer settings need a restart — check the effect after it, not before. Propose rather than change
  unasked.
