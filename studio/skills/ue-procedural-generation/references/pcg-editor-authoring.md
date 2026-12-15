# Building and debugging PCG graphs in the editor

`pcg-node-reference.md` is the node catalogue. This file is the **editor workflow**: authoring a
scatter graph, the traps that report success and produce nothing, sizing a run before filling a
world, natural-looking distribution, user parameters, and the zero-instance triage order.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-pcg-scattering`
> (+ `wiring.md`), Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream states it was
> verified against UE 5.5.4. PCG ships from 5.2, is Beta in 5.4–5.6 and production-ready from
> 5.7; it is an optional plugin, off by default. Upstream drove the editor through its own
> plugin tools; the workflow is rewritten here for Epic's `PCGToolset` and the editor Python
> API. Not re-verified here — the pinned engine wins on conflict.

## Driving it from this studio

- **Epic MCP** (`ue5-mcp` §0): `PCGToolset` (31 tools on 5.8) covers graph authoring and
  execution — read its schemas with `describe_toolset` before the first write. Actors (the PCG
  volume) go through `ActorTools`; screenshots through `EditorAppToolset`.
- **Python fallback:** `unreal.PCGGraph` node and edge calls (`add_node_of_type`, `add_edge`)
  plus `set_editor_property` on each node's settings object — check names with `help()` on the
  pinned engine before relying on them.
- Order of work: **survey the level** (which level, is there a landscape, existing PCG volumes and
  which graphs they use) → **author the whole graph** → **place a volume** sized to the area →
  **generate** → read back how many instances actually appeared → save.

No landscape in the level? Create one first (`landscape-rvt.md`). A World Partition landscape must
be split into streaming proxies the way the editor does, or samplers find no surface.

## Five traps that report success and produce nothing

1. **A sampler fed from the graph Input samples nothing.** It needs an explicit landscape source:
   `PCGGetLandscapeSettings → SurfaceSampler.Surface → StaticMeshSpawner → Output`.
2. **The graph endpoints have inverted pin names** — the Input node's (output-side) pin is `In`,
   the Output node's (input-side) pin is `Out`. Their real node names are `DefaultInputNode` /
   `DefaultOutputNode`. Name a pin explicitly only where a node has several (`Surface` above), and
   read the graph back to confirm each edge landed.
3. **Spawner meshes are four levels down.** Property paths, indices grow the array:
   `MeshSelectorParameters.MeshEntries[0].Descriptor.StaticMesh` = `/Game/Trees/SM_Oak`,
   `MeshSelectorParameters.MeshEntries[0].Weight` = 5. A mixed forest is one `MeshEntries[n]` pair
   per species; `Weight` sets relative frequency.
4. **Attribute selectors are one string with their own text format**, not an object:
   `InputSource` = `PCGBegin(Distance)PCGEnd` (custom attribute), `TargetAttribute` =
   `PCGBegin($Density)PCGEnd` (point property, `$`), `ThresholdAttribute` =
   `PCGBegin(@Last)PCGEnd` (previous attribute). Writing only the attribute name used to
   half-apply upstream: the name landed, the attribute-vs-point-property flag kept its old value,
   and the graph generated zero instances with no error. Read an existing selector back and copy
   its shape.
5. **A whole-graph "replace" write clears everything but Input and Output first**; a "merge"
   keeps undeclared nodes — after a merge, list the nodes and look for leftovers.

## Size it before filling the world

Instances ≈ `PointsPerSquaredMeter` × area in m², before filters — 0.01 over 2 km × 2 km is 40,000
trees; grass at 1/m² over 1 km² is a million. Tell the user the estimate before a large run:

1. **Trial on a small volume** (~5000 × 5000 cm over typical terrain): generate, read the instance
   count and elapsed time, scale both by the area ratio — that is the full-size forecast.
2. **Cull distance on every spawner entry**, in cm:
   `MeshSelectorParameters.MeshEntries[0].Descriptor.InstanceEndCullDistance` = 20000. Repeat per
   entry, sized by mesh (grass far shorter than trees) — props drawn to the horizon are the usual
   cost.
3. **Then full size.** Remove the trial volume, place the real one; whole-world coverage is a
   partitioned component (below).

## Distribution that looks natural

The default output is evenly spaced, identical-looking trees on cliffs. Three nodes between the
sampler and the spawner fix it:

- **Slope:** `PCGNormalToDensitySettings` sets density to the cosine of the slope;
  `PCGDensityFilterSettings` `LowerBound` 0.87 keeps slopes under ~30°, 0.71 under ~45°.
- **Spacing:** `PCGSelfPruningSettings` removes points whose bounds overlap. Bounds come from the
  sampler's `PointExtents` (half-size, cm) — set X/Y to the mesh footprint (~300 for a tree crown),
  or the spacing has nothing to do with the mesh.
- **Seed:** every random node has a `Seed`; same seed, same layout. "换一种分布" = change the seed,
  not the density. Two samplers with identical settings produce identical points, so trees and
  rocks land on top of each other — give them different seeds.

Reference graph — forest avoiding steep slopes, spaced, culled at 200 m:
`GetLandscape → SurfaceSampler(PointsPerSquaredMeter 0.01, PointExtents 300/300/100).Surface →
NormalToDensity → DensityFilter(LowerBound 0.87, UpperBound 1.0) → SelfPruning →
StaticMeshSpawner(mesh, weight 1, InstanceEndCullDistance 20000) → Output`.

**Check it in the level, not the count.** Instances > 0 proves something spawned, not that it looks
right: screenshot from about eye height and look for floating or buried meshes, bare patches and
visible grid rows. For "is it slow now", compare stats before and after generating and say it is an
editor snapshot.

**Blast radius:** one graph can sit on several volumes and levels — list them (and other levels'
references) before editing the graph, and say so. Generating also wipes that volume's previous
output.

## "I want to tune these values in the details panel" — user parameters

That is the graph's **user parameters** (`UserParameters` property bag): types `bool int32 int64
float double name string text object softobject class`. Never silently retype an existing
parameter — remove it first. Wire a parameter with a `PCGUserParameterGetSettings` node into the
target node's **Overrides** pin; changing the value on the component then regenerates.

**Create the parameters before placing the volume.** A placed PCG component keeps its own copy of
the bag: upstream measured a volume spawned before the parameters existed sitting on
`is_overridden=true` with a stale value while three graph edits never reached it (20 → 20 → 20).
Right order: create parameters, wire them, then place. Already placed → edit the value on the
component, or delete and re-place the volume.

Do not fake this with a separate "parameter actor" read through `PCGGetActorPropertySettings` — it
works, but the tuning UI ends up on an unrelated actor. The exception is **5.2–5.4**, where the
property bag lives in an experimental plugin that is off by default: there the actor route is the
only one, and you should say so.

## Zero instances — check in this order

1. The generation log — the engine states the reason there.
2. Re-run with per-node verbose output — every node reports what its pins received.
3. Structural checks: Output unwired, Input unwired, `Surface` pin unfed, orphan nodes, a spawner
   without a mesh, World Partition.
4. Only then the level: does the volume overlap terrain at all?

To separate a broken graph from a bare level, run a `PCGCreatePointsGridSettings → spawner →
Output` graph: it generates points from nothing, so instances prove the pipeline works.

Instance counts on the volume exclude partitioned output — a partitioned component puts meshes on
`PCGPartitionActor`s; count those separately.

## World Partition

Unloaded cells hold no landscape proxy at all, so a sampler correctly finds no surface — load the
region before generating. To cover the whole world the user ticks **Is Partitioned** on the PCG
component (the engine function that registers this change is not reflected, so scripts setting
the raw property don't take effect); PCG then generates per grid cell. Baking every cell is the
World Partition PCG Builder commandlet's job; for gameplay use runtime generation with
hierarchical generation.

## PCG missing

If PCG tools or nodes are absent, the plugin is missing or disabled: engines before 5.2 have no
PCG; otherwise enable it under Edit → Plugins and restart.
