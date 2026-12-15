# Deviations the pipeline applies (each is reported, none is silent)

| ID | Where | What 5.8.3 does | What the pipeline does | Evidence |
|---|---|---|---|---|
| D-1 | S5, sequences with ALS animation modifiers | UE 5.8.3's `FootstepAnimEventsModifier` (same settings: SampleRate 120, GroundThreshold 1.5, ball_l/ball_r) generates different sync markers than the ones shipped in 8 sequences (e.g. `A_Als_Crouch_Walk_Backward` generates only `Left@1.067`; shipped `Left@1.067 Right@0.500`); `CalculateRotationYawSpeed` curves can differ in the last bits | The reconstructed modifier is attached and applied (user data + applied record exist as in the source); its output is then compared **bit-exact** with the spec and replaced by the spec's markers/curves wherever not identical, reported as `sync_markers_overridden_with_spec` / curve overrides | `D:/ALSRecon/evidence/target/modifier_overrides.json`, item `construct_report` |
| D-2 | S8 `CR_Als` | Getter variable nodes carry default text with struct members renamed before 4.18 (`bFeetTransformValid`, `bFeetTransformsValid`); 5.8 cannot create the node from UE's own generated command | Getter defaults replayed empty (a getter reads the variable; its pin default is unused) | `normalize_recipes.py` `rigvm_commands` |
| D-3 | S8 `CR_Als` | UE's generated `bind_pin_to_variable` creates auto-named nodes that collide with names later commands expect | Bindings rewritten as explicit named nodes + links from the reference model; the rest run last; the diff compares "variable feeds pin" relations | same |
| D-4 | all | UE text export writes floats with 6 decimals (`LexToString` / `%f`), which does not give back every value: a key at 14/30 s is written `0.466667` (true value 0.46666667), so a rebuild from text alone lands a few 10^-7 off — enough to move a notify or sync event across a frame boundary at 1/60 s (observed: quick-stop foot, get-up side) | Every float/double leaf the text does not round-trip is exported bit-exact beside it (`<Key>@exact`, `curve_exact`, `default_exact`: `path=IEEE bits;…`), written back after the text import, and compared bit-exact. The text itself is still compared with tolerance 1e-5, and values below 1e-4 equal an omitted default; an all-zero struct present only because of `-0.0` equals the default. Two stores recompute what is written, and the builder solves for the input instead: **animation curves** — the data model keeps curves as sequencer channels and regenerates its float curves from them when no controller bracket is open, which can move a tangent by an ulp; `SetCurveKeysExact` (called outside brackets) nudges each key field by its ulp error until the regenerated curve is bit-exact. **Level actor transforms** — every construction script reruns when the editor loads a level (`ULevel::IncrementalRunConstructionScripts`) and re-attaches attached actors keeping their world transform (`ActorConstruction.cpp`), so the relative transform read after loading is a recomputation of the saved one; the level builder reloads, nudges each bit-exact leaf by its ulp error, saves, and reloads until the loaded value is the reference's (report `load_time_transforms_solved`; `TextRenderActor10` needed one nudge) | `ALSBridgeUtils.cpp` `ExactFloats`, `ALSBridgeAssetBuilder.cpp` `SetCurveKeysExact`, `ALSBridgeLevels.cpp` `SolveLoadedRelativeTransforms`, `semantic_diff.py` `props`; gate tests `ExactFloatGate` |
| D-5 | S10 inner call prototypes (`AnimGraphNode_CallFunction`) | 5.8 `FBlueprintNodeStatics::CreateSelfPin` types the self pin `object<Class>` for functions declared on a native parent; the reference data carries `self` | Treated as equivalent in the diff (same function, same call site) | `BlueprintNodeStatics.cpp:48` |
| D-6 | S8 `CR_Als` compiled VM | The VM is compiler output: memory field names carry a hash of each function's asset path (`/ALS/...` vs `/Game/ALSR/...`), and the compiler deduplicates literals by value text (the replay normalises `false`/`''` to `False`), so 4 literals of the pinned VM (`bDrawDebug`, `bUseCurrentInput`, `DebugSettings`, local `MovingAmount` default — all restating defaults) are shared with other literals in the target. Recompiling the pinned graph with 5.8.3 reproduces the pinned VM exactly (hash 2365651700), so this is not an engine-version effect | The VM is never imported. The diff compares it semantically: executed function sequence identical; every constant present on both sides equal; a constant present on one side only must equal the default the target model pin holds; an IO-vs-input pin difference is accepted only for a pin the reference binds to a variable (D-3). **Limitation:** a constant missing from the VM while its model pin still holds the value is not detected by this rule (mutation test); the VM is compiled from the model in the same run, and the runtime foot-IK probe is the behaviour check | `D:/ALSRecon/evidence/reference/recompiled_5.8.3/`, `semantic_diff.py` `rigvm_vm` |
| D-7 | `B_Als_MovingObject` (spline template); the 5 user-defined structs | UE 5.8 writes two values on its own when it saves or compiles, whatever the content: `USplineComponent::LastAuthority` on every save, and `UUserDefinedStruct::PropertyIDs` on every struct compile. The pinned assets predate both (the reference holds neither) | **Accepted as 6 narrow exceptions** (user decision and verification 2026-10-03, § D-7): `spec/accepted-deviations.json` lists each (asset package, object, field); `semantic_diff.py` applies an entry only to exactly that key and only when the value equals the engine's derivation (`LastAuthority` = `SplineCurves`; `PropertyIDs` = exactly the struct's members). The same field anywhere else, or another value, is a difference | `semantic_diff.py` `ACCEPTED`, `engine_stamp_issue`; gate tests `EngineStampGate` (incl. `test_exception_is_narrow_*`, `test_without_the_accepted_file_the_stamp_fails`); probes `D:/ALSRecon/evidence/deviations/D-7/` |
| D-8 | all reconstructed items | The editor's build paths have side effects a loaded asset does not show: `PostPlacedNewNode` sets `bAllowInertializationForSelfTransitions = true` on new transitions only (the compiler bakes it into the runtime transition); `PostEditChangeProperty` sizes a static mesh component's `MaterialSlotsOverlayMaterial`; a component class override (`ComponentClassOverrides`) applied after the first compile leaves the native component's values (`Camera` `Settings = None`); spawn parameters leave `SpawnCollisionHandlingMethod` on the actor; spawning a landscape sets `bIncludeGridSizeInNameForLandscapeActors` (`ALandscape::PostActorCreated`) and `ALandscape::Import` its `ReimportDestinationLayerGuid` | Each side effect is undone where it happens (snapshot before the callback, restore what the recipe does not set; CDO subobjects reset to their archetype outside the recipe; spawn override reset; the landscape's recorded actor values are set after Import and compared). **What is copied:** `FPropertySnapshot` holds typed copies (`FProperty::CopyCompleteValue`) of the *same target object's* own reflected property values, taken immediately before the editor callback, and writes back only the properties the callback changed and the recipe does not list; `ResetUnlistedToArchetype` copies, the same way, from the object's archetype in the target (the parent class's default subobject, i.e. native defaults or a parent Blueprint the pipeline built from its own recipe). Instanced/subobject references are excluded. No package, serialized object or byte range of any reference or source asset is read or copied; "binary" in older notes meant "typed in-memory value, not UE text". **Gate:** reconstructed items are compared strictly — a value the target holds that the reference does not is a difference unless the recipe lists it under `not_compared` with a reason or compares it under `derived` | `ALSBridgeUtils.cpp` `FPropertySnapshot`, `ResetUnlistedToArchetype`; `semantic_diff.py` `compare(strict=None)`; gate tests `StrictExtraGate` |
| D-9 | S16 levels (`L_Als_Playground`) | When the editor loads a level it reruns the construction scripts (deferred until static meshes finish compiling, `ULevel::DeferRunningConstructionScripts`). The pinned level was stored by an older engine and an older `B_Als_MovingObject`: 5.8.3 regenerates 150 overlay-material arrays (`MaterialSlotsOverlayMaterial`, new in 5.8's `SetParameterValueOnMaterials`) and 151 dynamic materials (renamed `MID_<Material>_0`), discards a stale spline `Duration` on 2 moving objects, rebuilds 2–3 spline reparameterisation tables, and recomputes one attached actor's relative location (8 ulps, `TextRenderActor10`) | Both sides are compared **after load**: the reference level is exported from the reference editor after `LoadMap` with asset compilation finished (`export_reference.py --postload-levels`), the rebuilt level after the same reload. Authored values the reference's own load changes are taken from that post-load export (listed in the recipe's `not_rebuilt`); construction-created dynamic materials and the properties that point at them are compared under `construction_output`. Every level export finishes asset compilation (deferred construction) and collects garbage first, so what is exported does not depend on mesh-compile timing | stored vs post-load evidence: `D:/ALSRecon/evidence/reference/raw_20261001_v8_before_gc_export` vs `raw_postload`; `normalize_levels.py` `_settle_on_load`, `_construction_output`; gate tests `ConstructionOutputGate`, `LevelNormalization` |
| D-10 | S16 `L_Als_Playground` landscape | `ALandscape::Import` derives the heightmap textures from the declared heights: normals (B, A) and lower mips recomputed from the current heights, and texture settings of its own. The pinned level persists other values: 2 stale interior normals, a different outer-edge normal rule (471 of 508 edge texels), edge normals in mips 1-5, 2 LOD 2 heights one unit apart, mips 6-7 | **Repaired, no exception** (user decision 2026-10-03: the proposed exception rejected). The recipe records every texel of every mip of both heightmap roles (field-level values exported from the reference editor); the builder writes them through the bridge after Import and the recorded texture settings (`ApplyRecordedHeightmapTexels`); the comparison is exact in every mip of both roles, texture settings included. Survives save / reload, derived-data rebuild and cooking (§ D-10) | `ALSBridgeLevels.cpp` `ApplyRecordedHeightmapTexels`; `ALSBridgeVerification.cpp` `ExportLandscapeHeightmapData`, `CaptureView`; `semantic_diff.py` `normals_diff`, `heightmap_mips_diff`; gate tests `LandscapeNormalsGate`, `LandscapeMipsGate`, `LandscapeHeightmapEndToEnd`; `scripts/acceptance/d10_cooked_texels.py`, `d10_captures.py`, `d10_lit_sessions.py` |
| D-11 | S4 `MS_Als_Footstep` (variable init nodes) | UE 5.8's MetaSound builder names a graph variable's init node by its class full name (`InitVariable.WaveAsset:Array`; `FinalizeNode` in `AddGraphVariable`, `MetasoundFrontendDocumentBuilder.cpp:1525`); the pinned document carries the earlier short name (`WaveAsset:Array`). No builder API sets a node's name | **Accepted as 3 narrow exceptions** (user decision and verification 2026-10-03, § D-11), one per variable: the name difference is accepted only while `normalize_metasound.variable_mapping` verifies that variable's mapping to its init node (type, initial value, init node class/version/literals, accessor / mutator links, edges) and the name equals the builder's derivation; an unverified mapping is a difference | `semantic_diff.py` `metasound_diff`; `normalize_metasound.py` `variable_mapping`; gate tests `MetaSoundGate`; audio evidence `D:/ALSRecon/evidence/deviations/D-11/` |
| D-12 | Runtime `multiplayer`, observation `mp_server_moving_on_client` (the client's simulated proxy of the moving listen-server character) | The proxy's smoothed rotation mid-movement varies run to run on both sides (real-time packet timing in a PIE listen server) | **Original record kept: envelope FAIL** (sessions 1+2; the 3-session envelope is supporting evidence only). Protocol v1 (`procedures/d12-protocol-v1.json`): set 2 PASS, set 3 FAIL, both kept. Protocol v2 (`procedures/d12-protocol-v2.json`, user decision 2026-10-04: outcome classes with frequencies, session-paired, predeclared): PASS, kept with the disclosure that effective conditions were not matched. **Acceptance is decided by protocol v3** (`procedures/d12-protocol-v3.json`: paced runs, effective conditions verified per run, early-turn endpoint) on a new independent evaluation set; § D-12 | `envelope.json` (`20261002T214234/multiplayer`, FAIL); `scripts/acceptance/d12_protocol.py`, `d12_protocol_v2.py`, `d12_protocol_v3.py`; `D:/ALSRecon/evidence/deviations/D-12/` |

## Behavioural effect and status of each deviation

A deviation listed here is **not** an accepted exemption. "Resolved" means the target reproduces the reference's data
(and, where tested, behaviour); "no effect found" is an analysis the user may accept or reject; "open" stays unresolved.

| ID | Cause | Behavioural effect | Status | Evidence |
|---|---|---|---|---|
| D-1 | 5.8.3 `FootstepAnimEventsModifier` / `CalculateRotationYawSpeed` generate different output than the pinned assets carry | None at runtime once replaced: markers and curves are the reference's, bit-exact. Without the replacement, foot sync (FootPlanted) would differ in 8 sequences | Resolved (recorded values written through the animation data model; the modifier itself is reconstructed and applied) | S5 records; runtime `FootPlanted` comparison |
| D-2 | Pre-4.18 member names in getter pin defaults | None (a getter's pin default is not read) | Resolved | CR_Als VM compare |
| D-3 | UE's generated variable bindings collide on names | None (same variable→pin relations, compiled VM compared) | Resolved | CR_Als VM compare |
| D-4 | UE text keeps 6 decimals; engine recomputes curves / attached transforms | Without it: notifies and sync events move across frames (observed: quick-stop foot, get-up side) | Resolved (bit-exact) | `ExactFloatGate`; runtime core |
| D-5 | 5.8 types a native parent's self pin `object<Class>` | None (same call target) | Resolved | S10 |
| D-6 | VM literals hashed by asset path / deduplicated | None found; **detection limitation**: a constant missing from the VM while its model pin holds the value would not be caught | Open limitation. Behaviour: the compiled `CR_Als` programs are value-identical (same opcode sequence; every operand resolves to the same type and bytes; `DumpRigVM`, `D:/ALSRecon/evidence/runtime/rigvm_dump/`), and the animation output pose is bit-identical in idle and walking (`pose_exact`, `20261002T182108`). *Superseded:* the earlier citation "foot / hand IK bones equal to the reference" (`20261002T000613`) came from the 1e-6-rounded pose comparison, which hid the hierarchy defect below | mutation test in `test_gates.py`; `pose_exact` `20261002T182108` |
| D-7 | 5.8 save/compile stamps (`LastAuthority`, `PropertyIDs`) on content the pinned assets predate | None found and verified (§ D-7): authority behaviour (the spline samples are bit-identical; the only reader of `LastAuthority` does not run with 5.8.3 settings), property identity resolution (every member resolves by GUID and by name; cross-project loads equal both ways), bindings (none read either value), serialization (tagged round trips equal; only the tag format carries member GUIDs) | **Accepted** (user decision 2026-10-03; 6 narrow exceptions) | § D-7; `spec/accepted-deviations.json` |
| D-8 | Editor build paths write values a loaded asset does not show | Real effects when not undone: self-transition inertialization on ~260 transitions; camera `Settings = None` (no camera animation) | Resolved by undoing each side effect; strict gate catches any new one; runtime compiled-transition and camera checks | `StrictExtraGate`; runtime `baked_transitions`, camera |
| D-9 | Stored level data from an older engine/Blueprint version; construction reruns on load | In the editor and PIE none (both sides run the same construction). Packaged: a cooked level keeps its stored construction output; the reference's stored dynamic materials have the same parent and parameter values as the 5.8.3-regenerated ones (151/151), the stale spline `Duration` is overwritten at BeginPlay by `MovementDuration` (same value) | Resolved for editor/PIE; packaged equivalence argued from the evidence, the packaged reference is not run | dynamic-material parameter comparison 2026-10-01; packaged target smoke test |
| D-10 | 5.8 Import recomputes the heightmap's derived texels; the pinned level persists older ones | Before the repair: direct-light rendering differed next to the differing texels. After: every texel of every mip equal, in the editor, after a derived-data rebuild and in the cooked level; direct-light captures bit-identical; full-lighting captures equal when both editors load the level the same way (§ D-10) | **Resolved by repair** (recorded texels rebuilt; no exception) | § D-10; `D:/ALSRecon/evidence/deviations/D-10/repair/` |
| D-11 | 5.8 MetaSound builder names variable init nodes by class full name | None found and verified (§ D-11): the mapping of each variable to its init node, the initial values (wave references), connectivity and references are equal; offline renders play waves of the right array within the patch's pitch / volume ranges on both sides | **Accepted** (user decision 2026-10-03; 3 narrow exceptions, conditional on the verified mapping) | § D-11; `spec/accepted-deviations.json` |
| D-12 | Network-timing variation of the client's simulated proxy | Original envelope FAIL; protocol v1 set 2 PASS, set 3 FAIL (a three-valued metric whose median the reference's own sets disagree on) — all kept (§ D-12) | Protocol v2: PASS at a4b93f6 (38 endpoints and part A), **kept with its disclosure**: the effective latency in simulation frames was not matched between editors (review 2026-10-04). **Protocol v3 (acceptance): PASS** at 71d60e7 on a fresh independent set (part A 225/225; 40/40 endpoints over 14 usable sessions; 51 of 544 runs with unverified conditions, listed) | § D-12; `D:/ALSRecon/evidence/deviations/D-12/` |

## D-7: verification and the accepted exceptions (2026-10-03)

**Decision** (user, 2026-10-03): accepted only if verified that the engine-generated metadata changes neither authority
behaviour, property identity resolution, bindings nor serialization behaviour, as a narrow field-specific exception
with evidence; not a field category. **Verified**; 6 entries in `spec/accepted-deviations.json`.

**Exact difference** (every item checked; no reference export holds either value):

| Item | Property | Reference (after load) | Target (built in 5.8.3) |
|---|---|---|---|
| `B_Als_MovingObject`, SCS template `MovementSpline` (`USplineComponent`) | `LastAuthority` | not set (`ELastAuthority::Unset`) | `SplineCurves` |
| `F_Als_AnimationSlot`, `F_Als_BlendProfile`, `F_Als_BoneRetargetingEntry`, `F_Als_Socket`, `F_Als_VirtualBone` (`UUserDefinedStruct`) | `PropertyIDs` | empty | one `(ID = member VarGuid, Name = member property name)` per member |

**Why reconstruction produces it; why it cannot be removed.** `USplineComponent::Serialize` writes `LastAuthority` on
every save (`SplineComponent.cpp:505-509`, `SplineCurves` with 5.8.3's default `SplineComponent.UseSplineCurves=1`);
the 5.8 struct compiler fills `PropertyIDs` on every compile (`UserDefinedStructureCompilerUtils.cpp:306-329`). `Unset`
is never written by a 5.8 save; `PropertyIDs` is private, refilled by every compile.

**Verification** (bridge `ALSBridgeAssetToolset.ProbeEngineStamps`, read-only; `D:/ALSRecon/evidence/deviations/D-7/`
`probe.reference.json`, `probe.target.json`, `probe.reference_reads_target.json`):

| Concern | Check | Result |
|---|---|---|
| Authority behaviour | The only reader of `LastAuthority` is the load-time `Synchronize` lambda (`SplineComponent.cpp:541-560`), editor-only and gated by `SplineComponent.SynchronizeOnLoad` (default false; no config sets it). Measured: 33 exact samples (location and rotation bits along the spline) of the spline in both projects | Bit-identical (33/33). Property flags `0048001040000200` on both sides: private, not replicated, not Blueprint-visible, not editable |
| Property identity resolution | Per struct member: `FindPropertyNameFromGuid` / `FindPropertyGuidFromName` in the target; name lookup in the reference | Every member resolves by GUID and by name (target `ArePropertyGuidsAvailable` true, reference false: the reference resolves by name, which still works) |
| Serialization | Tagged round trip (`FMemoryWriter` + `FObjectAndNameAsStringProxyArchive`) of each struct's default and of the 6 `B_Als_SkeletonAssetActions` CDO arrays that use the structs; each project's bytes loaded by the other project | Round trips equal on both sides; cross-loads equal both ways (`foreign_equal` true for all 5 structs and 6 arrays). Only the format differs: target tags carry the member GUIDs (e.g. `Slots` 2376 vs 2024 bytes); the loaded values are identical |
| Bindings | Readers of either value in the engine source; users of the 5 structs | None: `PropertyIDs` is read only by tagged-property serialization (`Class.cpp:1334`, `:1675` load; `:2039` save, not when cooking) and its own `Find*`; the structs are used only by the editor utility `B_Als_SkeletonAssetActions` |

**The exception** (`semantic_diff.py`): an engine-written value the reference does not hold is accepted only when
`spec/accepted-deviations.json` lists exactly that (asset package, object, field) and the value satisfies the entry's
rule (`spline_save_authority`: `SplineCurves`; `struct_members`: exactly the members' (VarGuid, VarName)). Gate tests:
`EngineStampGate.test_exception_is_narrow_other_asset_fails`, `test_exception_is_narrow_other_struct_fails`,
`test_without_the_accepted_file_the_stamp_fails`, `test_accepted_file_lists_exactly_the_verified_occurrences`.

**Limitations.** Not exercised: `SplineComponent.UseSplineCurves=0` / `ForceLastAuthority` / `SynchronizeOnLoad=1`;
editing the spline or renaming struct members in the editor; the packaged game.

## D-10: proposed exception rejected; reconstruction repaired (2026-10-03)

**Decision** (user, 2026-10-03): the proposed exception is rejected and the reconstruction repaired. A faithful
reconstruction reproduces the pinned reference's authored and persisted data, stale normals included where they affect
appearance; newly recomputed results are not silently substituted. Exact field-level normal and mip values may be
recorded in the specification and rebuilt through the bridge; no source package, opaque serialized object or asset
byte range is copied. The texture-setting checks and the all-mip comparison stay. Full landscape audit:
`references/landscape-audit.md`. Evidence: `D:/ALSRecon/evidence/deviations/D-10/` (`repair/README.md` indexes the
repair evidence).

**What differed** (unchanged findings, now repaired). The 5.8.3 `ALandscape::Import` derives the heightmap textures
from the declared heights; the pinned level persists other values in them:

| Data | Reference (persisted) vs 5.8.3 Import, before the repair | After the repair |
|---|---|---|
| Full-resolution heights (mip 0, R/G, 16129 vertices) | identical (always were) | identical |
| Mip 0 normals (B/A) | 471 of 508 outer-edge texels differ (up to 21 / 13 steps; the reference's border rule is not identified); 2 interior texels (41, 69), (43, 69) one step apart: the reference stored them from an earlier height state and never recomputed them (`d10_interior_texels.py`: 94 two-height prior states reproduce both, no one-height change does) | identical, both roles |
| Lower mips 1-5 (LOD n renders mip n) | normals differ on each mip's outer edge (234, 115, 58, 26, 11 texels); mip 2 heights differ at texels (7, 15), (23, 15) by one unit (0.125 cm: the downsampling's rounding), i.e. two LOD 2 vertices | identical |
| Mips 6-7 (past the last LOD, 5) | differ entirely | identical in the editor (source and platform data); not proven in the cooked file (see Survival) |
| Texture settings (`OodleTextureSdkVersion`, `CompressionQuality`) | written by Import | fixed earlier (recorded values set after Import); any difference is a FAIL |

The earlier wording "heights identical" meant the full-resolution heights only; the LOD 2 heights (mip 2) did differ at
two texels, as the table states. Collision is built from the full-resolution heights: `CollisionHash` of the 4
collision components was and is equal.

**The repair.** The recipe (`spec/recipes/ALSExtras/Levels/L_Als_Playground.json`, actor `Landscape_1`,
`heightmap_textures`) records, per role (final heightmap, edit-layer heightmap), the normals of every mip 0 texel and
the heights and normals of every texel of mips 1-7, as values with their sha1, exported from the reference editor after
load. The builder (`ALSBridgeLevels.cpp` `ApplyRecordedHeightmapTexels`, after `ALandscape::Import` and the texture
settings) brings the layer content up to date, then per role locks the texture source: mip 0's heights must hash to
the recorded heights (else FAIL: the normals would not belong to these heights), B/A of every mip 0 texel are set to the
recorded normals, every texel of every lower mip to the recorded heights and normals; `PostEditChange` rebuilds the
platform data from that source. A landscape not up to date afterwards is a FAIL (a layer update would recompute normals
and mips). It stays up to date because the landscape's own content hash (`ULandscapeTextureHash`) covers only the
height channels. The comparison (`semantic_diff.py` `normals_diff`, `heightmap_mips_diff`) is exact: any differing
texel in any mip of either role is a FAIL; there is no D-10 entry in `spec/accepted-deviations.json`.

**Survival.**
- Save and reload: the rebuilt level verified PASS (0 differences) after an editor restart
  (`ALSRTarget/Saved/ALSR/evidence/20261003T074825`); at the frozen delivery 4eda883 the Playground was rebuilt by
  the frozen builder (PASS, 0 differences) and the verify after an editor restart gave 264 PASS, 0 FAIL, no OPEN
  DEVIATION (`D:/ALSRecon/evidence/revision-4eda883/`).
- Derived data: bridge `ExportLandscapeHeightmapData` forces the textures' platform data to rebuild from the source and
  reads every platform mip: source and platform mips byte-identical between the projects, platform equal to source, also
  after both editors restarted (`repair/platform_data*.json`).
- Cooking: `scripts/acceptance/d10_cooked_texels.py` cooks the target's Playground (Windows, loose files) and searches
  the cooked level for the bytes UE 5.8 must have written for the reference's recorded texels, built with a port of the
  engine's `CompressMipToBulkData` (mips at least 32 texels wide: delta-coded heights without the duplicated component
  border, then the mip's outer-edge normals; smaller mips raw): mips 0-2 (compressed) and 3-5 (raw) found, 6-7 too
  short to prove (`repair/cooked_texels.json`); the target's pre-repair texels are not found in the same files (negative
  control). **Scope of the cooked comparison:** it proves mips 0-5. Mips 6-7 (16 and 4 bytes) are reported but not
  counted as proof: sequences that short can match by chance (they were found at the offsets the layout of mips 3-5
  predicts, which supports but does not prove them). They are not needed for the rendered landscape: the renderer's last
  LOD stays 5 even while the heightmap streams (`LandscapeRender.cpp` 1572-1576: `MinStreamedLOD` capped at
  CeilLogTwo(64) - 1 = 5); the vertex factory samples mip `LodValue` and, for LOD morphing, mip `LodValue + 1` weighted
  by `MorphAlpha`, which is 0 at LOD 5 because the blended section LOD cannot exceed 5 (`LandscapeVertexFactory.ush`
  654-686, `CalcLOD`), so mip 6 is fetched with zero weight and mip 7 never; collision uses its own heightfield data
  (`CollisionHash` equal). Mips 6-7 are verified exactly in the editor (verify, `ExportLandscapeHeightmapData`), not in
  the cooked file. Engine design to note: a cooked heightmap carries no interior normals for mips 0-2; `DecompressMip`
  recomputes them from the heights at load, in any project, so the reference's two stale interior normals do not reach
  a packaged game of either project.

**Visual result.**
- Direct light (directional light only, manual exposure, no temporal effects, sky lighting, atmosphere, fog or clouds;
  compilation and streaming finished): 5 views (two interior vertices, west edge top and grazing, LOD 2 vertices, whole
  landscape) at engine LOD, LOD 2 and LOD 5, 3 captures per project: **bit-identical** between the projects in every
  view (`repair/final_direct_lod*/render_effect.json`).
- Full lighting (sky light, atmosphere, fog, clouds): the sky light's captured cubemap is not saved with a level. In
  the editor it is captured when the level loads and, if shaders, textures or meshes are still compiling then, captured
  again once they finish (`SkyLightComponent.cpp` `UpdateSkyCaptureContentsArray`). The target project opens the
  Playground at editor startup (`spec/project-config.json` `EditorStartupMap`, a scope decision: the pinned repository
  is a plugin without a project config); the reference host project does not. The earlier lit captures therefore
  compared a target whose sky light kept its load-time capture with a reference whose sky light had been captured again
  (`repair/final_lit_lod*`, `repair/lit_sessions_dev/`). Started the same way (`launch_editor.py --map`), the projects
  give the same sequence (`repair/lit_load_path/`, 2 editor sessions per arm): both on the Playground at startup, every
  lit capture equal (load-time capture kept on both sides); both on another map with the Playground loaded afterwards,
  the same values on both sides, capture repeated after compilation. Recaptured on request, the projects differ by
  amounts of the order of each project's own change between recaptures; attributing that to the animated sky's timing
  is **unproven** (no same-time comparison). The load-path difference involves no persisted value, and the direct-light
  captures are bit-identical.
- A second capture-tool defect: right after an editor started, a close view's textures could still be at a lower mip
  while the streaming manager reported nothing in flight (the captures were repeatable but incomplete:
  `repair/startup_series/A_cmdline`, first target capture 0.25237 against 0.251099 from 5 s on, landscape data
  unchanged throughout). `CaptureView` now forces every texture of the level's primitives' materials and the landscape
  heightmaps fully resident and FAILs a capture when one is not (`repair/startup_series/A_cmdline_forced_resident`: the
  first capture after startup equals the steady state in both projects).
- At the frozen delivery 4eda883 (`D:/ALSRecon/evidence/revision-4eda883/d10/`, fixed capture tool): direct light, 5
  views at engine LOD, LOD 2 and LOD 5, bit-identical between the projects in every view; platform data rebuilt and
  identical; full lighting by load path (arms A and B, 2 sessions each): every load-time capture and every direct
  capture identical between the projects; sky recaptured on request: up to 1e-3 luminance apart (mean about 1e-4),
  repeatable per arm. **Unproven explanation:** the animated sky sampled at different moments (the reference editor
  starts about 40 s before the target); no same-time comparison has been made. Cooked bytes: mips 0-5 proven, 6-7 not
  proven (`cooked_texels.json`; scope above).

**Capture-tool defect found and fixed.** `CaptureView` set its show flags on the component before registering it;
`USceneCaptureComponent::OnRegister` (`UpdateShowFlags`) resets them to the archetype's and applies only
`ShowFlagSettings`, so every earlier "direct light only" capture (`captures_direct_v2`-`v4`, `captures_v5_lod*`,
`repair/captures_lod*`) was in fact taken with default show flags, sky light included; each of those directories now
carries `INVALID_FOR_DIRECT_LIGHT.md`. The measured-effect table of the
rejected proposal was therefore mislabelled. The tool now passes the flags through `SetShowFlagSettings` and reads every
flag back after registration (a flag not in effect is a FAIL); `repair/bisect*` show the defect and the fix.

**History.** Revision 620aa9d proposed a narrow exception (`proposed` in `spec/accepted-deviations.json`, OPEN
DEVIATION status); the user rejected it on 2026-10-03; the entry and its comparator rule were removed.

## D-11: verification and the accepted exceptions (2026-10-03)

**Decision** (user, 2026-10-03): internal node-name differences accepted only if variable initialization, graph
connectivity, references and audio behaviour remain equivalent, with comparison through a verified semantic mapping
rather than dropping node names. **Verified**; 3 entries in `spec/accepted-deviations.json`, one per variable.

**Mapping** (`normalize_metasound.variable_mapping`, used by `semantic_diff.metasound_diff` on every comparison): the
target variable is matched by name; its init node is the node named by its own `VariableNodeID` link (not found by
name). Verified when the variable's type and literal (initial value: the wave array) are equal; the init node is a
Variable node of the reference init node's class and version with the same input literals; the accessor, mutator and
deferred-accessor links name the same nodes; and the init node's edges go to the same nodes and vertices.
`MS_Als_Footstep`: `StepWaves`, `WalkWaves`, `LandWaves` all verified
(`D:/ALSRecon/evidence/deviations/D-11/variable_mapping.target_verify_20261002T183316.json`). The name difference is
accepted only for a verified variable and only when the name equals the builder's derivation (Namespace.Name of the
init node class); otherwise it is a difference, and an unverified mapping is a difference of its own.

**Audio behaviour.** The patch's random nodes seed from `FPlatformTime::Cycles` when `Seed = -1`
(`MetasoundRandomNode.h:479`, `MetasoundArrayRandomNode.cpp:108`), so renders are not sample-identical between runs or
projects; the check is what each one-shot is. Bridge `RenderMetaSound` renders the source offline (its own generator,
main device rate) 30 times per `FootstepType` (0, 1, 2) in each project, `ExportSoundWavePCM` exports the input waves,
and `scripts/acceptance/footstep_audio_identify.py` identifies each render's wave, playback pitch and volume
(`identification.json`). Expected per type from the recipe graph: type 0 `StepWaves` (3 waves), pitch -4..0, volume
0.45..0.5; type 1 `WalkWaves` (5 waves), pitch -4..0, volume 0.4..0.5; type 2 `LandWaves` (2 waves), pitch -4..0,
volume 1.

| Type | Side | Renders | Identified | Wave in the type's array | Pitch in range | Volume in range |
|---|---|---|---|---|---|---|
| 0 | reference / target | 30 / 30 | 29 / 30 | 29 / 30 | 29 / 30 | 29 / 30 |
| 1 | reference / target | 30 / 30 | 29 / 30 | 29 / 30 | 29 / 30 | 28 / 29 |
| 2 | reference / target | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 |

Every wave of each array appears on both sides. The one silent reference render per type 0 / 1 is the render harness
starting before the waves finished loading (silent output, no wave), not a graph difference. The volume outside the
range on one render per side for type 1 is 0.514 against a 0.5 maximum (+0.01 allowance): the gain estimate's error
(output scale calibrated on type 2), the same on both sides.

**Limitations.** Offline renders, not the audio device mix; connectivity and references compared structurally, audio
behaviour compared statistically per one-shot (identity, pitch, volume), not sample by sample.

## Found and fixed: rounded Control Rig hierarchy (2026-10-02)

Not a deviation (nothing remains open): a reconstruction defect found through the multiplayer runtime FAIL, fixed in the
delivery, gated, and re-verified.

**Symptom.** Multiplayer (listen server + client): the host's end yaw after ragdoll and get-up was 8.765° in 13 of 18
target runs, a value the reference never produced (reference −0.964 / −0.977, target −0.974 / 8.765 across 18 runs
each; envelope FAIL). The client's copy matched on both sides.

**Chain, each link measured.**
1. ALS turns in place counter-clockwise when the view-relative yaw exceeds 175° (`UAlsRotation::RemapAngleForCounterClockwiseRotation`,
   `CounterClockwiseRotationAngleThreshold = 5`). The target's get-up yaw (−176.11) crossed that line, the reference's
   (−173.29 / −171.05) did not, so the turn went the other way round and ended 9.7° apart (`mp_ragdoll_diag`,
   `D:/ALSRecon/evidence/runtime/20261002T171853`).
2. The get-up yaw comes from the ragdoll's rest pose. With every value written bit-exact (`bodies_exact`), the reference
   and target ragdolls are identical through frame 72 and differ from frame 73, the frame the left foot reaches the
   ground; the same on a runtime-spawned engine box (`ragdoll_frames` `20261002T174224`, `ragdoll_box` `20261002T172757`). Within a project the fresh ragdoll
   is bit-deterministic across runs.
3. Not physics: the physics inputs are equal (particle unique indices, mass, inertia, centre of mass, damping, solver
   iterations, materials, collision responses — `physics_inventory`, `20261002T175240`); two engine cubes dropped on the
   same floor are bit-identical (`cube_drop`, `20261002T175240`); Chaos deterministic mode changes nothing
   (`ragdoll_frames_det`, `20261002T174848`).
4. Animation: with the animation-driven joint targets frozen after the ragdoll starts (`bUpdateJointsFromAnimation`
   off), the ragdolls are bit-identical to frame 200 (`ragdoll_frozen_*`, `20261002T175827`). The first differing joint targets
   are the left leg's (thigh, calf, foot) at frame 73 (`ragdoll_frames`, `20261002T180154`).
5. Foot IK: even idle and walking, the animation output differs in the leg chains only (knee quaternion component
   0.14112766 vs 0.14112701), deterministically, below the 1e-6 rounding of the pose comparison (`pose_exact`,
   `20261002T180238`).
6. `CR_Als`: the compiled programs are value-identical (`DumpRigVM`), but the **rig hierarchy** is not. UE's RigVM command
   list (`GeneratePythonCommands`) writes each bone's initial transform as 6-decimal text with an Euler rotation; the
   rebuilt rig's initial pose differed from the source by up to 4.8e-7 cm in translation and 4.1e-5 in quaternion
   components (78 of 79 bones; quaternion signs flipped). The rig computes from that pose (chain lengths, the 0.99
   leg-stretch clamp of the foot target), hence the last-digit difference in the leg IK, which the ragdoll's
   animation-driven motors carry into a chaotic simulation.

**Why the structural gate passed it.** The hierarchy was never compared: `rigvm_python` is excluded from the diff and the
hierarchy subobject has no properties.

**Fix (delivery, not the target).** The bridge exports the hierarchy bit-exact (`hierarchy_exact`: initial and current
local transform of every bone, null and control) and the Control Rig builder sets it after the command replay with the
engine's forced setter (`URigHierarchy::SetTransform` skips a value equal within tolerance, which the rounded replay is
by construction), then checks every element bit-for-bit. `semantic_diff.py` `rig_hierarchy` compares it bit-exact and
reports a recipe without it. Gate tests `RigHierarchyGate`; mutants "rig hierarchy not compared", "rig hierarchy compared
within tolerance". The reference export was snapshotted first
(`D:/ALSRecon/evidence/reference/raw_20261002_before_hierarchy_exact/`); the new export left everything else unchanged.

**After the fix** (`ALSRTarget`, `CR_Als` and its dependents rebuilt by the pipeline): `CR_Als` PASS with the exact
hierarchy; animation output bit-identical idle and walking; fresh ragdoll bit-identical to frame 200 (was 30–60 cm
apart); multiplayer host end yaw −0.977 in all 6 runs on both sides (`20261002T182203`). The formal runtime evidence is
the post-restart sessions recorded in the final report.

**Lesson recorded.** A pose comparison rounded to 1e-6 cannot certify a scenario where animation drives physics: a
difference below the rounding becomes centimetres. The exact diagnostics (`procedures/README.md` § 7) locate such causes.


## Found and fixed: stale animation derived data (bundle rehearsal, 2026-10-05/06)

Not a deviation: a toolchain defect of the accepted revision `3e3ad76` (code R13 `c59e3c7`), found after its acceptance
by the rehearsal of the portable delivery bundle (`D:/ALSRecon/work/bundle-rehearsal-3e3ad76/`: `steps.log`,
`DIAG_D1_PLAN.md`, `DIAG_D2_PLAN.md`, `DIAG_D5_PLAN.md`, `diag-*`; the bundle's `REHEARSAL.md`; plans written before the
runs).

- **Symptom.** The rehearsal built a new target exactly as the bundle README says; verify gave 264 PASS. Run against
  the reference with the derived-data cache it was built with, that target FAILed every runtime scenario: footsteps 35,
  locomotion 230, transitions 223, core 72, playground 4 and multiplayer 63 differences (D3). In footsteps, from the
  spawn observation on, the target played a dynamic transition montage and its camera sat at z 91.3 instead of 157.6.
- **Isolation.**
  - The same target with the shared cache (D1 R2) or a new cache (D2a) PASSed footsteps.
  - The H attempt-3 target with the rehearsal's cache PASSed (D1 R1).
  - The H attempt-3 target with a copy of its own build cache FAILed footsteps with the identical 35 differences (D2b).
  - With a cache recomputed from the finished assets, the rehearsal target PASSed footsteps, locomotion, transitions,
    core and playground (D4).
- **Located (D5).** Two verifies of the target were taken, one with the build cache and one with the recomputed cache.
  Twelve sequences differed in their compiled curve values (`evaluated_curves`, the curves sampled through the
  compressed data): the stand and crouch transitions, dynamic transitions, stops and the two landing additives. The
  differences are in `AllowTransitions` and `FootstepSoundBlock` at time 0 (build cache 0, finished asset -1 or 1),
  and in `FootstepSoundBlock` along `A_Als_Land_Light_Additive`. Verify compares asset content, not derived data, so it
  saw nothing; the saved assets were correct.
- **Mechanism.** It was found in the engine source and the editor logs of the R15 rehearsal
  (`D:/ALSRecon/work/rehearsal-0bdb0f7/ALSRRehearsal/Saved/Logs/`).
  - Every data-model change outside a controller bracket starts an asynchronous compression
    (`UAnimSequence::OnModelModified` → `BeginCacheDerivedDataForCurrentPlatform`). It is keyed by the model's content
    GUID, the skeleton, the additive settings and reference pose, and the compression settings
    (`UAnimSequence::CreateDerivedDataKey`).
  - The task stores its result in the cache (`FAnimationSequenceAsyncCacheTask::LaunchCompressionTask` → `PutValue`,
    logged as "Storing compressed animation data for ..., at AnimationSequence/<key>").
  - The build editor stored `A_Als_Stop_Left` under the finished state's key twice during its own `BuildFromRecipe` step
    (03:16:25). That was computed from the sequence's in-memory state while it was being built.
  - The pipeline's reload from disk then computed a different value for the same key. The cache logged "Cache put found
    non-deterministic value with new hash ... and existing hash ..." and kept the existing, stale value.
  - A later session fetched it: the build-cache verify of the R15 rehearsal stored nothing and fetched everything.
  - All affected sequences are additive (`AAT_RotationOffsetMeshSpace`) with the reference pose sequence
    `A_Als_Stand_Pose`; 12 of its 15 dependents carry the block curves. Which in-memory state the stale compression
    read is not established further; the fix does not depend on it.
- **Why acceptance missed it.** The building target and the H target were compared on the shared cache. There the keys
  of the finished sequences already held entries computed from the reference's own assets, which carry the same keys.
- **Two fixes that did not work** (kept in history: R14 `19f1e38`, R15 `0bdb0f7`):
  - R14 bypassed the cache (`a.SkipDDC 1`) around the bridge's building operations.
  - R15 set it for the whole build session.
  - `a.SkipDDC` only stops the compression task from reading the cache; the write (`PutValue`) happens anyway.
  - Both rehearsals FAILed the derived-data check (12 and 11 sequences) and the runtime session with the target's own
    cache, in all five exact scenarios: R14 footsteps 35, locomotion 224, transitions 221, core 74, playground 4
    differences; R15 35, 227, 223, 74, 4. Records: `D:/ALSRecon/work/rehearsal-19f1e38/RESULT.md` and
    `rehearsal-0bdb0f7/RESULT.md`.
  - R16 removes both mechanisms.
- **Fix, R16.** The editor that builds uses a derived-data cache that is thrown away.
  - `launch_editor.py --build-cache` starts it with `<ALSR_DDC>/build-session` as its cache root.
  - `pipeline.py sanitize`, and `build` before it builds anything, refuse any other editor. They check the bridge's
    `GetBridgeInfo` `ddc_root`, the editor's `UE-LocalDataCachePath`.
  - `run_resilient.py` relaunches a crashed editor with `--build-cache`.
  - After the build, the editor is stopped and launched without the flag. That session (verify, the acceptance checks,
    packaging, runtime use) computes the derived data from the saved, finished assets and is the first to write it to
    the cache.
  - This is what diagnostics D2a and D4 already showed working: a target run with a cache that did not see its build
    behaves like the reference.
- **R16 results.**
  - **Cold-cache rehearsal at R16 `cbebad5`: PASS** (`D:/ALSRecon/work/rehearsal-cbebad5/RESULT.md`). The build editor
    ran on `DDC/build-session` (`GetBridgeInfo` `ddc_root`), and the verify editor computed every sequence fresh. No
    "non-deterministic value" appeared in any editor log.
  - Verify 264 PASS; acceptance checks, package smoke and idempotence PASS.
  - **Derived-data check PASS:** 128 sequences, 0 differing.
  - **Runtime with a copy of the cache the target uses: PASS** in footsteps, locomotion, transitions, core and
    playground, 0 differences each. Before the fix, these were FAIL in all five.
  - **Suite at R16 on the building target** (`D:/ALSRecon/evidence/revision-cbebad5/`, identity verified before every
    part): **PASS** — identity OK at every restart; D-10 direct captures bit-identical, derived data identical, lit as before; verify **264 PASS, 0 FAIL**; coverage, config, references, idempotence PASS; two runtime sessions (`runtime/20261006T044819`, `20261006T050547`) with footsteps, locomotion, transitions, core and playground identical, the four exact pools PASS (worst 0), multiplayer a diagnostic FAIL, envelopes PASS; input isolation PASS; package smoke PASS (10/10, a smoke test); cooked texels mips 0-5 proven; ALSRefactored guard PASS; 194 offline tests OK; 95/95 mutants caught. The core v4 and D-12 v3 timelines and play-session code are unchanged since R13; their results on fresh sets come from H attempt-4's operator runs.
  - **Correction (2026-10-06, R17): "95/95 mutants caught" above is overstated.** The mutation check copied the package
    without `inputs/`, so both `BuildCacheGate` sanitize tests errored in all 95 mutant runs
    (`D:/ALSRecon/evidence/revision-cbebad5/mutation_check.txt`). "sanitize without the build-cache check" was counted as
    caught only through those errors, so R16 did not show it caught; the other 94 were also caught by other tests.
    Since R17 the check copies `inputs/`, an unmutated copy must pass before any mutant is judged, and the refusal tests
    report a reached `SanitizeInputs` or `BuildFromRecipe` as an assertion failure instead of an error escaping the fake.
    R17 result (`D:/ALSRecon/evidence/r17-mutation/mutation_check.txt`): the baseline passes and 96/96 mutants are
    caught. Every build-cache mutant and "H request allows background tasks" is caught by an assertion failure. Six older
    mutants (five "core v2: …", "core v3 validity recurses …") are caught by errors that the mutant itself causes: an
    expected difference that comes back as None and is then indexed, and the recursion that mutant is designed to produce.
  - **Correction (2026-10-06): H attempt-4 never reached its operator runs.** Its session was cut short
    (`D:/ALSRecon/H/attempt-4/OUTCOME.md`, INCOMPLETE), so the core v4 and D-12 v3 results on fresh sets come from a
    later attempt's operator runs.
- **Regression checks.**
  - `BuildCacheGate`: sanitize refuses an editor on any other cache root; build refuses only when it would build an
    item, so idempotence still runs in a normal session; `launch_editor.py --build-cache` gives the root;
    `run_resilient.py` relaunches with the flag; the bridge reports `ddc_root`. 6 mutants.
  - `scripts/acceptance/derived_data_check.py` (`DerivedDataCheckGate`, 1 mutant): every sequence's compiled curves
    are identical between a verify with the cache the target uses and one with a new cache. On the D5 exports and both
    failed rehearsals it FAILs, naming the stale sequences.
  - The cold-cache rehearsal runs the rehearsal target against the reference with a copy of the cache it uses.
  - The fresh session runs the derived-data check, and the operator runs on a copy of the H target's cache
    (acceptance-handoff).
- **Kept on record.** The `3e3ad76` acceptance and its results stay, together with this finding. Its runtime results
  hold for a target whose derived data was computed from the finished assets; a target run with its own build-time
  cache was not covered.

## Found and fixed: fresh-project defects (H attempt-2 and cold-cache rehearsals, 2026-10-04)

Not deviations: toolchain defects that a fresh project with a fresh derived-data cache exposes and that repeated runs on
the building project (warm shared cache, several pipeline runs) had hidden. Found by the fresh-session acceptance
attempt-2 (`D:/ALSRecon/H/attempt-2/OUTCOME.md`; delivery fb627b8) and by cold-cache rehearsals of the fresh session's
steps (`D:/ALSRecon/work/rehearsal-*/`: a new project from a new bundle, an empty derived-data cache, the session's
steps in order on port 8014, the building editors stopped; each directory has `steps.log` and `RESULT.md`).

1. **Skeleton changed during animation compression** (attempt-2, FAIL at S1): UE 5.8 compresses a sequence on a worker
   thread that reads the live sequence; sanitizing `SK_Als` removed 11 virtual bones while builds of its 127 sequences
   still held the old bone container (`Array index out of bounds: 68 into an array of size 68` in
   `FAnimationSequenceAsyncCacheTask`). R6 `0150d49`: every asynchronous build finishes before a skeleton changes and
   before `SaveAssets` writes (`FAssetCompilingManager::FinishAllCompilation`; animation compression is registered with
   it, `AssetCompilingManager.cpp:548`).
2. **Sequence property written during compression** (rehearsal at R7, FAIL at S1): sanitize closed a curve bracket
   (which starts a build) and then wrote `AdditiveAnimType` / `RefPoseType` / `RefPoseSeq` directly while it ran (ACL
   `!bIsAdditive || bIsAdditiveBakedIntoRaw`). Data-controller changes take the model's evaluation lock; direct property
   writes do not. R8 `4f6389b`: the builds finish before every direct write to a sequence (sanitize: before the first
   change and after the bracket; builder: before the property import, the modifiers and the reconciliation).
3. **Dependency cycle in one pass** (rehearsal at R6): `B_Als_PlayerController` <-> `W_Als_Hud` cannot be ordered;
   `W_Als_Hud`, built first, could not resolve its cast target (verify, coverage, the package cook and idempotence failed
   on it; a second run had always rebuilt it). R7 `5d574ce`: `run_resilient.py` builds a cycle member that failed in the
   pass once more when all its partners are built.
4. **Cycle partner after its partner's rebuild** (rehearsals at R6 and R8): rebuilding a cycle member deletes and
   recreates it, which clears its old class from the partner in memory. Left unsaved, the partner blocked the editor
   restart (R6); saved (R7), it kept a Create Widget node without a class (R8: verify, cook and idempotence failed). The
   saved partner references the member by path, which resolves to the rebuilt class on load. R9 `835cc17`: the partner
   is loaded again from disk (new bridge op `DiscardAndReloadAssets`: pipeline targets under `/Game/ALSR` only, no
   levels, every discarded package reported; `ReloadAssets` still refuses dirty packages).
5. **Idempotence parser** (rehearsal at R9): the repeat run's empty summary "cycle second pass: []" counted as an action.
   R10 `0200905`: `repeat_run_actions`.

Gate tests `AsyncBuildGuardGate`, `CycleSecondPassGate`, `IdempotenceActionsGate`; mutants for each (81 in all at R10).
No recipe, specification value or compared field changed.

**Rehearsal at R9** (`rehearsal-835cc17-2`, with the R10 idempotence parser re-checked on the same project): sanitize
PASS; S2-S17 in one pass PASS (cycle second pass rebuilt `W_Als_Hud`); restart without discarding any package PASS;
verify after restart **264 PASS, 0 FAIL**; coverage, config, references PASS; package smoke PASS (10/10, a smoke test);
idempotence PASS (264 skipped, 569 files unchanged). The final stop discarded one `L_Als_Playground` external actor
dirtied by loading the level (D-9 construction on load) under the README rule for generated target packages. **Second
rehearsal at R10** (`rehearsal-0200905`): PASS — sanitize; S2-S17 in one pass (cycle second pass); restart without
discarding any package; verify after restart **264 PASS, 0 FAIL**; coverage, config, references, idempotence PASS;
package smoke PASS (10/10, a smoke test); no assertion in either editor log; the final stop discarded one load-dirtied
`L_Als_Playground` external actor under the README rule (`RESULT.md`). Revisions R11-R13 change the runtime harness, the
play-session code and the core protocol scripts and procedures (v3, v4) only; the pipeline steps of the rehearsal are
unchanged.

## Core runtime scenario: first divergence, harness 2 and protocol v1 (2026-10-03)

**Record kept.** The § 7 envelope rule for `core` (ragdoll physics) FAILED at revisions 620aa9d and 6fd88ca
(`D:/ALSRecon/evidence/revision-620aa9d/`, `revision-6fd88ca/`); that rule and its results stay on record. The pooled
observation "target get-up x ≤ −370.2 in 8 of 18 runs, reference 1 of 18" was a post-hoc look and is exploratory only.

**Investigation** (user directive 2026-10-03: locate the earliest divergence, inspect the harness). Scenario
`core_trace` records every frame of the player character exactly: actor and mesh transform and velocity bit patterns
(`xb`), world time and frame delta (`wt`), hashes of the bone-space and component-space pose (`ph`, `cs`), of the
animation curves (`ch`) and of the rigid bodies (`bh`), simulating flag, ALS state, movement mode;
`core_trace_bodies` adds every rigid body's transform and velocities. `scripts/acceptance/core_trace_first_divergence.py`
reports, per pair of runs, the first differing frame and fields.

| Run (`D:/ALSRecon/evidence/runtime/…`) | Harness | First divergence |
|---|---|---|
| `20261003T075225` `core_trace` | 1 | every pair, reference × reference included: frame 2370 (sprint start; inputs at 2341), `xb ph cs ch bh` |
| `20261003T080423` `core_trace_seeded` | random generators reseeded | frame 1234 (reference 1 vs all) and 2896 (target 1 vs all), `wt` first: a frame in which the play world did not tick shifted the timeline |
| `20261003T081215` `core_trace` | 2, both editors playing at once | none: all 15 pairs identical on every field over 3481 frames, reference × target included |
| `20261003T084543` `core_trace_bodies` | 2, both editors at once | target 2 from frame 1403, target 3 from frame 2717, `bh` / `bodies` only: on frames 1403-1404 every kinematic body reports about twice the reference's velocity, with transforms, pose and state equal (identical again from 1405); 1 skipped world tick in reference 1 and target 1 |
| `20261003T084855` (target alone), `20261003T085113` (reference alone) | 2, one editor at a time | none: every run identical, bodies included; 0 skipped ticks |

Causes, each affecting both projects alike (no reconstruction difference was found at any frame):
1. **Random camera-shake phase.** Sprinting starts `B_Als_CameraShake_Sprint`, a wave oscillator whose
   `InitialOffsetType` is Random: each run draws its phase with `FMath::FRand`. ALS's `Input_OnMove` turns the move
   input by the player's view rotation (`GetPlayerViewPoint`), so the shake's random phase changes the movement.
2. **Skipped world ticks.** The harness counted engine iterations; an iteration in which the play world did not tick
   shifted every later step by a frame.
3. **Two editors playing at once.** Run concurrently, the editors' frames compete; with both playing, the kinematic bodies'
   velocities (derived from the pose change per physics step) doubled for a frame and world ticks were skipped. Neither occurred with one editor playing.

**Harness 2** (`runtime_tests.HARNESS_VERSION = 2`; bridge `RunTimeline` `count_world_ticks`, `rng_seed`):
frames are world ticks (a skipped iteration is counted in `skipped_engine_frames`, not played); the engine's global
random generators (`FMath::RandInit`, `FMath::SRandInit`) are reseeded with `rng_seed + frame` before every frame,
identically for both projects; the two editors play one after the other. Applied symmetrically to every measured
scenario and warm-up; the frozen D-12 v1 scenarios carry no harness marker and keep harness 1. Gate tests
`RuntimeHarnessGate`; mutant "runtime: harness 2 not applied".

**Protocol v1** (`procedures/core-protocol-v1.json`, `scripts/acceptance/core_protocol.py`), frozen after the
diagnosis and before any evaluation run (the manifest records the protocol, script and `runtime_tests.py` sha256, the
bridge identities and the git state, and `session` / `evaluate` refuse anything that differs): scenario
`core_trace_bodies` under harness 2; 3 editor sessions (both editors restarted between sessions) × 3 runs per side;
compared on every frame: `xb`, `wt.dt`, `ph`, `cs`, `ch`, `bh`, `bodies`, ALS state, movement mode, crouch, simulating
(the absolute world time is not compared: its base differs per session). Rule: every target run identical on every
compared field to at least one reference run, and 0 differences in the runtime gate's observations; no margin (the
development runs were bit-identical); fewer than 6 valid runs per side = INCONCLUSIVE. Development used the runs in the
table above only; a negative control (the concurrent-editor target 2 run) is reported FAIL by the evaluation. Gate tests
`CoreProtocolMetric`; mutants "core protocol: frames on one side only ignored", "core protocol: frame delta not compared".

**Result at the frozen delivery 4eda883: FAIL** (`D:/ALSRecon/evidence/core-protocol/evaluation-v1/`, `MANIFEST.json`
written 11:03:58 before the first run; 3 sessions, both editors restarted before each). 9 valid runs per side; the 9
reference runs identical to each other; 8 target runs identical to all 9 reference runs on every compared field of all
3481 frames, with 0 observation differences; target run s1.1 identical on every field except the kinematic bodies'
reported velocities on frames 677-678 and 1453-1454 (all 18 bodies about twice the reference's velocity on the first
frame and zero on the next; body transforms, pose, curves, state and frame delta identical). The rule is not changed
after this result.

**Diagnosis after the evaluation** (development data; diagnostic bridge `b181d0cf` with a per-frame field `pk`:
physics solver frame, pending deferred kinematic update, engine frame; `D:/ALSRecon/evidence/core-protocol/
glitch-diagnosis/`):
- Mechanism of the velocity pattern, from the engine source: a skeletal mesh's kinematic bone targets are deferred to
  the start of the next physics step (`FPhysScene_Chaos::MarkForPreSimKinematicUpdate`,
  `UpdateKinematicsOnDeferredSkelMeshes`), and Chaos derives a kinematic body's velocity from its target displacement
  over the step; a step that receives two frames' targets followed by one that receives none gives exactly this
  pattern. The `pk` field has not yet recorded a glitch frame.
- 48 single-editor runs (4 editor sessions x 6 runs per side, side order alternating): no velocity glitch; the solver
  advanced by one step on every frame of every run; 47 runs identical on every field. One target run (session D4,
  run 5) diverged from frame 2909 (mantling) in the bone pose only (actor transforms, curves and state identical),
  starting at 2e-5 cm in the upper body (head, arms, neck) and growing to 0.4 cm, to the end of the run.
- Every anomaly seen under harness 2 is a target run differing from other target runs, and every one so far was on the
  target side: single-editor runs 2 of 36 target, 0 of 36 reference (one-sided Fisher p = 0.25); with the
  concurrent-editor runs 4 of 42 vs 0 of 42 (p = 0.06). That difference is not established either way and is not
  attributed to noise.

**Diagnosis batch C1 (2026-10-04; plan, diff, identities and result in `D:/ALSRecon/evidence/diagnostic/core-batch-C1/`).**
Hypotheses written before the runs; diagnostic bridge with per-frame view inputs (`vw`), character / animation-instance
property hashes and a per-physics-step record of the pose sent to physics (its runs equal the evaluation runs bit for
bit). 36 runs with both editors playing at once, 24 isolated (counterbalanced):
- **Pose divergence: explained, a harness defect.** Two isolated target runs diverged; in both the first divergent
  input is the player's control rotation, changed by input from outside the timeline (the core scenario has no look
  step; in every other run the control rotation stays exactly 0), followed by the character's and animation instance's
  view state and the pose. The bridge did not isolate play sessions from the operating system's input, and the target
  editor, launched after the reference in every restart, was the exposed window on a machine in use. Fixed in the
  delivery: play sessions ignore viewport input while a timeline runs; every track row records the control rotation;
  a run whose control rotation changes without a step that explains it carries an issue (invalid in the protocols);
  `runtime_tests.py --isolation` pushes mouse-axis events through the viewport client's input path and requires the
  control rotation to stay unchanged, with a negative control that must change it. Gate tests `InputIsolationGate`.
- **Velocity event: not reproduced** (0 of 60 runs, including 36 under simultaneous load); its mechanism is not
  established. In its only isolated occurrence it changed nothing but the reported velocities of kinematic bodies on
  4 frames. All three velocity events so far were target runs, the exposed window as well; whether operating-system
  input processing perturbs frame timing enough to cause it is the next hypothesis to test.
- **Batch C2** (2026-10-04, `D:/ALSRecon/evidence/diagnostic/core-batch-C2/`): **INCONCLUSIVE** for the hypothesis that
  operating-system input messages cause the velocity event. 24 runs with a message poster started for each editor, no
  velocity event — but message delivery during the batch is not evidenced (the poster's record was lost when the
  driver stopped it, an operator defect); a standalone test of the poster after the batch does not repair that missing
  evidence.
- **The velocity event was unresolved at this point** (2026-10-04 morning; its mechanism was evidenced later the same
  day for two new occurrences by the per-step record, § Footsteps: first-render race / R5 suite; why the race occurs and
  why only in target runs is still not established). Its mechanism was not established then. Input isolation is not shown to have fixed it:
  it did not involve the control rotation or any other recorded input. It occurred 3 times (all target runs, all before
  input isolation: twice on 2026-10-03 with both editors playing at once, once in the isolated core v1 evaluation run
  target.s1.1 at 4eda883); it has not been observed in about 108 core runs since — an observation, not proof that it
  cannot recur. The three runs are kept (`runtime/20261003T084543/core_trace_bodies/result.target2.json`, `target3.json`,
  `core-protocol/evaluation-v1/core/result.target.s1.1.json`).
- The protocol v1 FAIL stands. A core protocol v2 was written only after the velocity's behavioural role was established
  (user decision 2026-10-04, option 1: § Core: velocity classification, § Core protocol v2).

## Core: velocity classification (2026-10-04)

**Question** (user decision 2026-10-04): can a non-simulating body's solver-derived velocity affect behaviour? Before
excluding it from the comparison: inspect the ALS, bridge and engine call paths; establish whether it feeds animation,
recovery, gameplay, collision interaction or physics simulation; classify body, field and sampling phase.

**Where the value comes from.** Each character-mesh body is a Chaos rigid particle. While it does not simulate it is
kinematic: the animation's bone transforms are sent as kinematic targets, deferred to the start of the next physics step
(`FPhysScene_Chaos::MarkForPreSimKinematicUpdate`, `UpdateKinematicsOnDeferredSkelMeshes`), and the solver reports the
target displacement over the step as the particle's linear and angular velocity. The bridge reads it with the body's
transform (`bodies`: 7 transform values, then 6 velocity values, bit patterns).

**Who reads it** (ALS source of the pinned plugin, identical in the reference and target projects:
`Plugins/ALS/Source/ALS/Private/AlsCharacter_Actions.cpp`):
- `StartRagdollingImplementation` (lines 790-823): capsule `NoCollision`, mesh `QueryAndPhysics`, `SetSimulatePhysics
  (true)`, then reads the **pelvis** linear velocity into `RagdollingState.Velocity` (806) and, with
  `bLimitInitialRagdollSpeed`, calls `ConstraintRagdollSpeed` (823), which reads and clamps **every** rigid body's
  linear velocity (1001-1024). At that moment the bodies have just been switched to simulating; the velocities read are
  the last ones the solver reported for the kinematic bodies.
- `RefreshRagdolling` (884, 959): the pelvis velocity and `ConstraintRagdollSpeed` while ragdolling — simulating bodies.
- `StopRagdollingImplementation` (1085-1089, 1152): mesh back to `QueryOnly`, capsule `QueryAndPhysics`; the character
  movement's velocity is set from `RagdollingState.Velocity` (recovery).
- The only other velocity ALS reads is the mantle target primitive's `GetComponentVelocity` (240): another object, not
  the character mesh.
- Animation: the recipes contain no RigidBody or AnimDynamics node; no animation path reads a physics body's velocity.
- Bridge: the trace only.
- Engine: a kinematic particle's velocity enters the solver through contacts and through joints with simulating
  particles. Outside ragdolling the mesh collision is `QueryOnly` (the `CharacterMesh` profile, `BaseEngine.ini` 3112,
  `Character.cpp` 130; measured: `mce` = 1 on every frame before the ragdoll in every run), so the mesh has no physics
  contacts, and no body of it simulates (`bsim` empty), so no joint couples a simulating body to a kinematic one.
  `UPrimitiveComponent::GetComponentVelocity` returns a body's physics velocity only while it simulates.

**Classification.**

| Body state, frame | Velocity fields | Behaviourally consumed | Protocol v2 |
|---|---|---|---|
| simulating (`bsim`) | linear, angular | yes: ragdoll physics, `RefreshRagdolling`, recovery | compared exactly |
| any body, mesh collision `PhysicsOnly` / `QueryAndPhysics` (`mce` 2, 3) | linear, angular | possibly: contacts | compared exactly |
| non-simulating, frames S-2 .. S of a transition S to simulating | linear, angular | yes: `StartRagdollingImplementation` / `ConstraintRagdollSpeed` read them at the start | compared exactly |
| non-simulating, `mce` 0 / 1, outside a transition window | linear, angular | no path found (ALS, bridge, engine) | **recorded, not compared; every difference listed as an anomaly** |

**Sampling phase.** Record f is sampled in the bridge's ticker after world tick f — its physics step and the pull of its
results — and before world tick f + 1 (measured: the solver frame in `pk` is f + 1 at record f). The ragdoll starts on
the game thread inside world tick S (the first record with a simulating body), before that tick's physics step, so the
velocities it reads are the ones pulled at the end of tick S-1: record S-1. The window S-2 .. S covers that frame with one
frame on either side. The per-step record is taken at `OnPhysScenePreTick`, after the deferred kinematic targets were
sent: it is what physics receives.

**Downstream detection.** Every path through which a velocity difference could act is compared exactly: the targets
sent to physics per step and the pose at the step, every body's transform every frame, the simulating bodies' velocities,
pose, curves, state, actor and mesh transforms, root motion and the observations. A difference in an excluded field that
changed anything would therefore show in a compared field. In the three recorded events nothing else differed in the
same or any later frame.

**Not resolved at the time of this classification.** This classification justifies the exclusion; it does not explain
the event. Its mechanism was unresolved here; its absence in later runs was an observation, not proof that it cannot
recur. (Later on 2026-10-04 the per-step record captured two new occurrences and evidenced the mechanism: a physics step
given the next frame's kinematic targets — § Footsteps: first-render race / R5 suite. The classification above is
unchanged by it: no pose, transform, state or later frame differed. Why the race occurs, and why only target runs have
shown it, is not established.) The exclusion is narrow (body
state, collision state and frame window decide it per body and frame), and the anomaly list makes any recurrence
visible in every v2 run, acceptance runs included.

## Core protocol v2 (2026-10-04)

`procedures/core-protocol-v2.json`, `scripts/acceptance/core_protocol_v2.py`. Scenario `core_trace_steps`: the core
scenario (idle, stances, overlays, aiming, gaits, jump, roll, mantle, ragdoll, get-up) under harness 2 and input
isolation, 3481 frames, with the per-physics-step record made a permanent part of the delivery's trace (bridge track
option `steps`, revision R4).

- **Alignment.** Frame f = the f-th world tick of play world 0; runs are aligned by frame number; physics steps by their
  order and the frame they belong to. **Simulation timing** is compared (world frame delta `wt.dt`, solver steps per frame,
  each step's delta); **wall-clock** values (`wc`, `frame_wall_ms`) and absolute counters (world time base, solver and
  engine frame numbers) are recorded, not compared.
- **Compared exactly (bit patterns or hashes of bit patterns), every frame:** actor location, rotation and velocity and
  mesh transform (`xb`), control rotation (`cr`), `wt.dt`, bone- and component-space pose hashes (`ph`, `cs`), animation
  curves (`ch`), ALS state (`p`), movement mode, crouch, root motion (`rm`: active montage — the source animation for a
  dynamic montage — and its position, root-motion sources, the animation root-motion translation), mesh collision state
  (`mce`), simulating bodies (`bsim`, `sim`), solver steps in the frame and whether a deferred kinematic update is still
  pending (`pk`); every body's transform; body velocities per § Core: velocity classification. **Every physics step:**
  step delta, hash of the kinematic targets of the non-simulating bodies, hash of their pose at the step, simulating
  body count, the frame it belongs to. **Per run:** timeline-step issues, the tracked frame set, the number of step
  records. **Observations:** `runtime_tests.compare`, 0 differences.
- **Validity** (could not assess → invalid): harness, play-session or isolation issues (external input), not harness 2,
  viewport input not ignored, a field missing, no step record; a reference run also when a timeline step failed or its
  frame or step count is not the declared one. A target run's timeline-step issues and counts are compared values.
- **Verdict:** FAIL when a valid target run is identical to no valid reference run or has observation differences against
  the one it matches; otherwise INCONCLUSIVE with fewer than 12 valid runs per side; otherwise PASS. No margins. Invalid
  runs, reference runs' mutual identity and every excluded-velocity anomaly (reference/reference and target/reference
  pairs) are reported with the verdict.
- **Sample, predeclared:** 4 editor sessions x 4 runs per side (16 per side), both editors restarted and identity
  verified before each session, one discarded warm-up per editor, side blocks of 2 counterbalanced (reference, target,
  target, reference in even sessions; the reverse in odd). A failed evaluation is not rerun unchanged.

**Development (existing data and instrumentation checks only;** `D:/ALSRecon/evidence/core-protocol/v2-development/`):
- Instrumentation effect (`instrumentation_effect_2.txt`; the first attempt, `instrumentation_effect/`, exposed a
  non-deterministic montage name in `rm` — dynamic montages are auto-numbered — fixed by recording the source
  animation): 2 runs per side with and 2 without the step record, both editors: every frame identical with and without
  it on both sides, no anomaly, step records identical across runs, one solver step per frame, real-time pace unchanged
  (reference 10.28 vs 10.44 ms per frame, target 10.32 vs 10.41).
- The v1 evaluation runs (`develop_eval_v1.json`, fields they predate not compared): 17 of 18 identical; target s1.1 is
  identical on every compared value with its excluded-velocity anomaly on frames 677-678 and 1453-1454 (18 bodies).
- Real runs with recorded defects (`real_defect_detection.txt`): the input-isolation runs of batch C1 (I2 target 3 and 4)
  FAIL at frames 978 and 4 (pose and body transforms); the D4 mantle divergence FAILs at frame 2909; the three velocity
  events are anomalies only (frames 677-678 / 1453-1454, 1403-1404, 2717-2718); a run without an event is identical.
- Last-bit changes injected into a real run pair (`real_run_mutations.txt`): a leg body's rotation and the pose hash
  (Control Rig precision class), a simulating body's velocity and location (ragdoll), a kinematic velocity at S-1
  (ragdoll start), a step's kinematic target hash, step delta and frame attribution, the deferred-update flag, the
  frame delta, the control rotation (input isolation), the actor transform at the mantle, root motion and curves: each a
  compared difference at its frame; a kinematic velocity at frame 1500 and at S-3: anomaly only.
- Gate tests `CoreProtocolV2Gate`; 12 mutants "core v2: …" in `tests/mutation_check.py`.

**Result at revision 71d60e7 (R4): PASS** (bridge `07f9b6103e9f0da3`; evaluation set
`D:/ALSRecon/evidence/core-protocol/evaluation-v2-71d60e7/`: `MANIFEST.json` written 2026-10-04 11:35:57 before the
first run, identity verified before the manifest and before each of the 4 sessions; 11:36-12:06). 16 of 16 runs per
side valid (no issue, harness 2, input isolated, 3481 frames, 3480 physics step records, every field present). The 16
reference runs are mutually identical; every one of the 16 target runs is identical to all 16 reference runs on every
compared value of every frame and physics step, with 0 runtime-gate observation differences; no excluded-velocity
anomaly in any compared pair. In every run the respawned player was first rendered at frame 4 (§ Footsteps: first-render
race). The protocol v1 FAIL of 4eda883 stays on record. Revision R5 changes only the footsteps scenario: the timeline this
protocol sends is byte-identical at R5 and the bridge unchanged
(`D:/ALSRecon/evidence/diagnostic/footsteps-F2/r4_r5_timelines.txt`).

**Core protocol v3 and v4 (2026-10-04/05).** v3 (`procedures/core-protocol-v3.json`, R11): v2 under harness 3. Its
first set (`evaluation-v3-d781b2f`, 32 runs without issue) was **not evaluated**: the evaluate step crashed (the script's
validity recursed into itself); the manifest pins the script, so the set is kept as collected and its outcome was not
looked at (`NOT_EVALUATED.md`); fixed with an end-to-end test (R12 `ca1609a`). Its second set (`evaluation-v3-ca1609a`):
**FAIL** — 15 of 16 target runs identical to all 16 reference runs; target s00.3 differed only in the physics-step record
of frame 323, which received the kinematic targets of frame 324 (the step-order event; excluded-velocity anomaly on
frames 323-324; every per-frame value equal). Diagnostic batch F5 (`D:/ALSRecon/evidence/diagnostic/step-order-F5/`):
`FPhysScene_Chaos::OnStartFrame` sends each skeletal mesh's current bones as kinematic targets on the game thread, and
under parallel animation evaluation whether the worker threads finished before it is a timing race; with
`a.ParallelAnimEvaluation 0` the 6 runs of both projects are identical (most steps then carry the event's alignment; the
alignment in some blocks between frames 2101 and 2891 is not explained). **Harness 4** (R13 `c59e3c7`): bridge timeline
option `game_thread_anim` (animation evaluated on the game thread for the run, the previous setting restored), requested
by `runtime_tests`; D-12 unchanged. **Core protocol v4** (`procedures/core-protocol-v4.json`, `core_protocol_v4.py`):
v3 under harness 4. **Result at R13 `c59e3c7`: PASS** (bridge `630185f512f20888`; `D:/ALSRecon/evidence/core-protocol/
evaluation-v4-c59e3c7/`, MANIFEST 2026-10-05 00:33:07 before the first run, identity verified before each of 4
sessions): 16 of 16 runs per side valid (render_ready, game_thread_anim); the reference runs mutually identical; every
target run identical to all 16 reference runs on every compared value of every frame and physics step, 0 observation
differences, no excluded-velocity anomaly. The v1 FAIL, the v2 PASS (harness 2), the unevaluated v3 set and the v3 FAIL
stay on record.

**Suite at R13 `c59e3c7`** (`D:/ALSRecon/evidence/revision-c59e3c7-run2/`, 2026-10-05; both editors restarted and the
identity verified — head, bridge `630185f512f20888`, project, assets, configuration — before every part): **PASS** —
identity OK at all 10 restarts; D-10 direct captures bit-identical (LOD -1, 2, 5), heightmap derived data identical, lit
captures by load path as before; verify after restart **264 PASS, 0 FAIL**; coverage, config, references and idempotence
PASS; two runtime sessions (`runtime/20261005T021335`, `20261005T023159`; every run played with `render_ready` and
`game_thread_anim`): footsteps, locomotion, transitions, core and playground identical across projects in both sessions,
the four exact pools **PASS** (6 runs per side, worst 0); multiplayer FAIL in both sessions and its envelope FAIL (one
target observation, head pose 0.093 cm; a diagnostic, network timing is decided by D-12 v3); core envelope PASS (a
diagnostic); input isolation PASS in both editors; package smoke PASS (10/10, a smoke test); cooked texels: mips 0-5
proven, 6-7 too short to prove; ALSRefactored guard PASS (1191 files, 0 changed); 183 offline tests OK; 88/88 mutants
caught. The D-12 v3 result of R4 applies at R13 for a stated reason, not by a new run: its three timelines, feed,
protocol and scripts are byte-identical between R4 and R13 (`r4_r13_d12_timelines.txt` in the suite directory), and the
bridge options added since (`render_ready`, `game_thread_anim`) are off unless a timeline requests them. Run 1 of this
suite (`D:/ALSRecon/evidence/revision-c59e3c7/ABORTED.md`) stopped before its verify step: the target editor hung at
startup waiting for the zen server at `[::1]` (procedures README § 8: the host refuses TCP to `::1`; the editor normally
falls back after 30 s) and was stopped with `stop_editor.py --force` after its PID was verified; nothing of run 1 is
used.

**What core v4 establishes:** in the core scenario under harness 4 (world-tick frames, reseeded random generators, input
isolation, characters rendered from a fixed frame, animation evaluated on the game thread), the target reproduces the
reference bit for bit in everything the reconstruction controls — pose, curves, ALS state, transforms, root motion,
frame and step timing and update order, the kinematic targets sent to physics, ragdoll physics and recovery — across 4
editor sessions. Under the engine's default parallel animation evaluation (the v2 set and the evaluated v3 set, 64
runs), the 32 reference runs were mutually identical and 31 of the 32 target runs identical to all of them, the one
exception being the step-order race. **What it does not establish:** behaviour that depends on render-thread or
worker-thread timing (removed from the measurement by harness 3 and 4); why the two races have been seen more often in
target runs; behaviour outside this scenario (the runtime pools); packaged behaviour (a smoke test).

**What v2 establishes** (kept): in the core scenario under harness 2 and input isolation, the target reproduces the
reference bit for bit in everything the reconstruction controls — pose, curves, ALS state, transforms, root motion,
frame and step timing and update order, the kinematic targets sent to physics, ragdoll physics and recovery — across 4
editor sessions. **What it does not establish:** the mechanism of the historical velocity event (unresolved; it did not
occur in these 32 runs, an observation); behaviour outside this scenario (the runtime pools); packaged behaviour (a
smoke test).

## Footsteps: first-render race (2026-10-04)

**Acceptance record (kept).** R4 suite, runtime session 1 (`runtime/20261004T153657`): footsteps FAIL, 5 differences,
all at observation `spawn` (frame 4, three frames after `respawn_players`): the five `Layer*` curves 0 in target runs 2
and 3, 1 in every other run; everything else equal. Session 2 PASS; pool over both sessions FAIL (worst 5).

**Diagnosis** (plans written before the runs; `D:/ALSRecon/evidence/diagnostic/footsteps-F1/`, `footsteps-F2/`):
- F1 (80 runs, the footsteps start traced every frame): in every run of both sides the Layer curves first read 1 on
  exactly the frame on which the respawned mesh was first rendered (`rr`; ALS's visibility-gated animation). That frame
  was 4, except one target run (5).
- F2 (80 runs, the render thread loaded identically on both sides by full resolution): first render at frame 5 in 1
  reference and 4 target runs, the curves following it in every run. A late first render is a game-thread /
  render-thread race both projects show: `bRecentlyRendered` is derived on the game thread from the render time the
  render thread records, which harness 2 does not control. Frames up to respawn + 2 were never rendered; the first
  render was at respawn + 3 or + 4 in all 160 traced runs.
- **Open observation:** whether the target is more prone to the race is not established: F2 alone 4 of 40 vs 1 of 40
  (two-sided Fisher p about 0.36); pooled over every harness-2 run with this measurement (R4 suite, F1, F2, different
  conditions) target 7 of 92, reference 1 of 92 (one-sided p about 0.03, pooled after the fact). No later observation of
  any affected run differed.

**Fix (revision R5).** The footsteps scenario observes the spawned state at frame 9 (respawn + 8, before the first
input at frame 10), where every run of both sides has rendered. `runtime_tests.RENDER_RACE_WINDOW` = respawn + 3 .. + 7
(the observed range with a margin); `RenderRaceGate` derives the scenario set (every registered scenario and the D-12
protocol's) and fails on any character observation inside the window (three diagnostic-only scenarios exempted by name
and reason); mutants "footsteps spawn observed in the first-render race window", "first-render race window narrowed".
Every other scenario timeline, the core v2 and D-12 v3 timelines included, is byte-identical between R4 and R5.

**R5 suite: the same race in the core scenario, and the velocity event captured** (`D:/ALSRecon/evidence/
revision-b5a19e8/`; diagnostic batch F3, plan before the runs, `D:/ALSRecon/evidence/diagnostic/core-render-F3/`).
- Runtime session 1 (`runtime/20261004T171929/core`, a diagnostic per the acceptance handoff — core acceptance is core
  protocol v2): target run 1 differed from every other run in the head pose at frames 120, 240 and 360 (0.115 cm /
  0.22 deg), equal again from frame 480; that run had a 65 ms real-time frame at frame 2. F3 delayed the first render
  identically on both sides (the player hidden at frame 1, shown at frame 2 → first render 5 in every run): the forced-
  late reference runs (4) are identical to each other and to a forced-late target run, and the R5 run's head pose at the
  three observations is bit-identical to that class. A late first render shifts the head-look state until about frame
  400 in both projects alike. On-time runs (first render 4) identical across sides; no control-rotation change.
- **Velocity event, mechanism evidenced:** two forced-late target runs differed from that class only in physics-step
  records, with the excluded-velocity anomaly on the same frames and every per-frame value equal: the step of frame f
  was given the kinematic targets of frame f + 1 (hashes equal to the reference's next step), and the next step the same
  again — two frames' displacement in one step, none in the next, which doubles and then zeroes the reported kinematic
  velocity: the pattern of the three historical events. An ordering race between the game thread's animation update
  and the physics step; no pose, transform, state or later frame changed. Seen in 2 of 6 target runs of that session, 0
  of 6 reference runs; the three historical events (no step record) were target runs too. Core protocol v2 compares the
  per-step targets, so a run with such an event fails it (its R4 evaluation set had none).
- **R10 suite: locomotion pool FAIL, the same race** (`D:/ALSRecon/evidence/revision-0200905/`, runtime session 1
  `runtime/20261004T214331`, target run 2: hand and arm pose 0.04-0.27 cm from frame 71 to the end of the run; session 2
  PASS). Diagnostic batch F4 (`D:/ALSRecon/evidence/diagnostic/locomotion-render-F4/`): with the first render delayed
  identically, the 3 reference and 3 target runs are identical to each other and the R10 run equals them at all 143
  observations (0.000000 cm). In locomotion a late first render changes the pose for the rest of the run, so any exact
  runtime gate can fail on render timing alone. **Harness 3** (R11 `d781b2f`): the bridge timeline option `render_ready`
  stamps every character's skinned meshes with the frame's world time at the timeline start and after a respawn
  (`UPrimitiveComponent::SetLastRenderTime`; the render thread's own writes take over within the 1 s window), so
  visibility-gated animation starts on a fixed frame in every run of both projects; `runtime_tests` scenarios request
  it, D-12's do not (timelines identical to R4). The footsteps fix of R5 is kept as a second safeguard.
- **Open observation (not established):** both thread races run in both projects' engine code, and both have been seen
  more often in target runs (late first render 7 of 92 vs 1 of 92 pooled; step order 6 events, all target — the sixth in
  the core v3 set at R12, § Core protocol v2 / v3 and v4). The physics and threading configuration of both projects is
  identical; D-12 v3 recorded the target editor not holding 60 Hz in 2 of 16 sessions. Whether the target editor's
  real-time behaviour differs, and why, is not established; no reconstructed value has been found that differs.

## D-12: original record and the predeclared protocol (2026-10-03)

**Original record (kept).** Observation `mp_server_moving_on_client` (world 1 = client, the server's character as a
simulated proxy), frame 1200, 89 frames into the server character's forward move:

| Session | Side | Server yaw (runs) | Client proxy yaw (runs) |
|---|---|---|---|
| `20261002T183350` | reference | 9.039, 9.039, 9.039 | 9.3769, 8.8194, 8.7672 |
| | target | 9.039, 9.039, 9.039 | 9.5256, 9.4644, 8.8706 |
| `20261002T214234` | reference | 9.039, 8.2294, 8.2294 | 8.7820, 8.8131, 8.7900 |
| | target | 9.039, 8.2294, 9.039 | 8.7724, 8.0145, 9.6241 |
| `20261002T215235` | reference | 9.039, 9.039, 9.039 | 9.5236, 9.4791, 9.5675 |
| | target | 8.2294, 9.039, 9.039 | 8.5472, 9.5519, 8.8458 |

Envelope rule (sessions 1+2, decided before the run): **FAIL**, one target run 0.7527 deg from its nearest reference
run against a reference spread of 0.6096 deg. The three-session envelope (decided after the FAIL) passes and is
supporting evidence only.

**Protocol v1** (`procedures/d12-protocol-v1.json`, `scripts/acceptance/d12_protocol.py`; user directive 2026-10-03).
Frozen before any evaluation run: its sha256, the script's sha256, the bridge identity and the git state are written
to the evaluation's `MANIFEST.json` before the first run, and `session` / `evaluate` refuse a protocol or script that
differs. Development used reference runs only (`D:/ALSRecon/evidence/deviations/D-12/development/`).

- **Part A, matched inputs** (animation / physics reconstruction): a `B_Als_Character` in the simulated-proxy role
  receives the recorded server states of `spec/d12/feed-A.json` (316 samples of a standalone run: ReplicatedMovement,
  server timestamp, movement mode, crouch, ALS replicated properties with their rep-notifies) every 2 frames through
  the replication entry points (bridge op `proxy_feed`). Engine replay (demorec / demoplay) was tried first and
  rejected: its start and frame timing vary between runs. Reference and target recordings of the feed are identical
  except the world-time base (stored relative). Development: 6 reference runs over 2 editor sessions identical.
  Pass: every target run has 0 differences against every reference run under the runtime gate's tolerances (pose
  0.1 cm / 0.1 deg per bone, curves 1e-3, discrete state exact) plus the proxy's per-frame mesh transform.
- **Part B, client smoothing** under no emulation (B0) and 60 ms fixed latency on server and client (B60), PIE listen
  server + client: simulated proxy (the server player's character on the client) and owning client (the client
  player's character), each against its server-side counterpart: signed lag, raw and lag-aligned position and yaw
  error (p95), convergence after the authoritative character rests, persistent offsets, visible snaps (> 5 cm or 5 deg
  per frame beyond the server's motion). Margins per metric = max(floor, range over the development runs); rule:
  |median(target) - median(reference)| <= margin and max(target) <= max(reference) + margin. 3 sessions x 3 runs per
  side and scenario; >= 6 valid runs per side or INCONCLUSIVE.
- **Development finding** that shaped part B: ALS evaluates a simulated proxy's pose only while it is rendered
  (`VisibilityBasedAnimTickOption` above AlwaysTickPose); unrendered, its `RotationYawSpeed` curve keeps the last value
  and `ApplyRotationYawSpeedAnimationCurve` keeps turning it (observed: +0.66 deg per frame after the server stopped,
  run-dependent). The scenarios keep the measured characters on screen and the tracker records `rr` / `vt`; a run in
  which a measured character's pose was not evaluated is invalid. The owning client's server copy does not turn in
  place (ALS ignores the rotation that client moves carry: `FaceRotation` is empty), hence the large owning-client yaw
  error on both sides.

**Result: PASS** (protocol v1, evaluation set 2, `D:/ALSRecon/evidence/deviations/D-12/evaluation-v1-set2/`:
`MANIFEST.json` written 2026-10-03 04:07:04 before the first run, protocol sha256 `ea6d67e8…`, script `92e72719…`,
bridge `5a97dcd52b651fc9` in the source and both projects; 3 editor sessions 04:07-04:23; `evaluation.json`).

- Set 1 (`evaluation-v1/`) was **aborted** before any part-B result was read: the operator ran the offline mutation
  check on the same machine during session s1's B0 runs (`evaluation-v1/ABORTED.md`). Its files are kept, not used.
- Part A: 9 reference and 9 target runs valid (proxy pose evaluated on every frame); each side's runs identical among
  themselves; all 81 reference x target comparisons with 0 differences (33 observations of pose, curves, state,
  blend spaces per run, plus the per-frame proxy transform).
- Part B: 9 valid runs per side for every condition and pair; every metric inside its margin:

| Condition, pair | Lag (frames) | Aligned pos p95 (cm) ref / tgt median | Aligned yaw p95 (deg) ref / tgt median | Convergence (frames) | Persistent offset | Snaps |
|---|---|---|---|---|---|---|
| B0 simulated proxy | -1 / -1 | 2.82 / 2.90 (margin 0.62) | 52.09 / 52.09 | 16 / 16 | 0 / 0 | 0 / 0 |
| B0 owning client | -2 / -2 | 2.50 / 2.50 | 89.75 / 89.75 | 0 / 0 | 0.002 cm / 0.002 cm | 0 / 0 |
| B60 simulated proxy | 3 / 3 | 2.93 / 3.03 (margin 0.51) | 52.09 / 53.72 (margin 1.63) | 21 / 21 | 0 / 0 | 0 / 0 |
| B60 owning client | -6 / -6 | 2.52 / 2.50 | 89.75 / 89.75 | 0 / 0 | 0 / 0 | 0 / 0 |

- **Read with care:** the simulated proxy's aligned yaw p95 takes one of two values in every run, 52.087 or 53.722 deg
  (a one-frame difference in when the proxy's turn in place starts); both occur on both sides (B0 reference 5 / 4,
  target 7 / 2; B60 reference 6 / 3, target 4 / 5 runs low / high). In B60 the target's median falls on the other
  value, so that metric passed with |median difference| equal to its margin (the margin is the reference's own
  development range, the gap between the two values). B60 simulated proxy `snap_max_cm`: target max 1.643 against a
  limit of 1.670 (reference max 1.170 + margin 0.5). No snap (> 5 cm or 5 deg) occurred in any run.
- **Limitations:** PIE in one process (listen server and client share the machine and the frame loop); emulated latency
  only (no loss, no jitter); two scenarios; owning-client turn in place is not mirrored on the server by ALS (both
  sides), so its yaw error measures that design, not smoothing quality. The original multiplayer envelope FAIL stays on
  record; this protocol is the evidence that replaces it for acceptance.

**Revalidation at the frozen delivery 4eda883: FAIL** (set 3, same protocol and script, own manifest written before
its first run: `D:/ALSRecon/evidence/deviations/D-12/evaluation-v1-set3-4eda883/`; run because the delivery changed
the play-session code). Part A PASS (every reference x target comparison 0 differences). Part B: B0 both pairs PASS,
B60 owning client PASS, **B60 simulated proxy FAIL on `err_yaw_raw_p95_deg`** (every other metric inside its margin):
reference median 61.158, target median 58.698, margin 1.174; both maxima 61.158. The metric takes one of three
values in every run, on both sides (a frame-phase class of the proxy's turn):

| Set | Side | 57.524 | 58.698 | 61.158 | Median |
|---|---|---|---|---|---|
| 2 (620aa9d) | reference | 4 | 4 | 1 | 58.698 |
| 2 | target | 2 | 6 | 1 | 58.698 |
| 3 (4eda883) | reference | 0 | 4 | 5 | 61.158 |
| 3 | target | 1 | 6 | 2 | 58.698 |

Every class occurs on both sides. The reference's own median moved by 2.46 between sets 2 and 3, more than the margin:
applied to the reference's set 2 against its set 3, the v1 rule fails as well. The margin (the reference's development
range) does not cover the set-to-set variation of a median over a three-valued outcome. Set 2's PASS and set 3's
FAIL are both kept; set 2 is **not** the current acceptance result (user decision 2026-10-04).

**Protocol v2** (user decision 2026-10-04; `procedures/d12-protocol-v2.json`, `scripts/acceptance/d12_protocol_v2.py`;
development record `D:/ALSRecon/evidence/deviations/D-12/v2-development/README.md`). Developed on existing observations
only (reference runs for the stability check; target runs only to count how often the two editors of a session differed
in lag state). Findings: at 60 ms the latency alignment is 3 or 4 frames, a state of the editor session's real-time
pacing that reference sessions alone disagree on, shared by the two editors of a session in 5 of 6 sessions; every
yaw-error percentile is a function of that lag and of the proxy's turn delay, whose lag-normalised **phase** (0 early,
1 one frame late, 2 two frames late) is the run's outcome class; the owning client's correction (a jump of more than
1.5 cm) occurs in some runs and not others. Design:
- outcome classes with frequencies: late turn (phase ≥ 1) by equivalence, margin 0.30; worst turn (phase ≥ 2) by
  non-inferiority, margin 0.15 (both bound the added mean turn delay at about 5 ms); owning-client correction by
  equivalence, margin 0.30;
- continuous behaviour: lag (0.5 frame), aligned position error p95 (0.5 cm), rotation error over time (mean aligned
  |yaw error|, 1 degree), convergence (2 frames), persistent offsets (0.5 cm / 0.5 degree); rare events (visible snap,
  failure to recover) by non-inferiority, margin 0.10;
- analysis: per session the target-minus-reference difference, two-sided 90 % t interval over sessions (session
  clustering), B60 endpoints stratified by each run's lag class, rare events by a Newcombe interval with design effect
  1 + (m - 1) x 0.1; PASS only with the interval inside the margin, FAIL entirely outside, otherwise INCONCLUSIVE;
- sample: 16 sessions x 8 runs per side per condition (+ part A, matched inputs, exact, 1 run per side per session),
  at least 12 usable sessions; counterbalanced side blocks; condition order per session from seed 20261004.
Reference-versus-reference stability (1000 simulated evaluations): paired 0.999 PASS, sessions mismatched with
probability 0.2: 0.90 PASS, 0 FAIL; unpaired: INCONCLUSIVE (the design needs the two editors to share the session state
in most sessions; the evaluation reports how often they did not). Injected regressions (turn one frame later, +1 cm,
correction every run) FAIL overall in every simulation. Frozen by the evaluation manifest before the first run of a
fresh set.

**Protocol v2 result: PASS** (revision a4b93f6, bridge 3fe3db8cb7f1b097; evaluation set
`D:/ALSRecon/evidence/deviations/D-12/evaluation-v2-a4b93f6/`: `MANIFEST.json` written 2026-10-04 02:18:33 before the
first run, protocol sha256 `5a4ddb3b…`, script `8094d968…`; identity verified before every one of the 16 sessions;
02:20-05:21; `evaluate.txt`, `evaluation.json`). Part A: 256 of 256 reference x target comparisons identical. Part B: all
38 endpoints PASS over 16 usable sessions, e.g. late-turn frequency D = -0.008 [-0.134, 0.118] (B0) and +0.022
[-0.094, 0.138] (B60), margin 0.30; worst-turn frequency D = 0.0 [-0.089, 0.089] (B60), margin 0.15; owning-client
correction +0.030 [-0.039, 0.098], margin 0.30; aligned position error p95 -0.049 cm [-0.326, 0.227] (B60), margin 0.5.
Observations reported with it (`pairing_and_classes.txt`): the two editors' B60 lag classes differed in 5 of 16
sessions (each session still shared a class, none was dropped); classes not seen in development occurred: phase -1
(turn one frame earlier than the development base) in 2 reference and 5 target runs, lag 2 in 2 target runs;
two-frames-late turns at 60 ms were far more frequent than in development (about 20 % of lag-3 runs on both sides).
*Correction (2026-10-04):* this paragraph first said "6 target runs" with phase -1; the class counts in `evaluation.json`
and `early_turn_and_lag2.txt` give 5 (the sixth run listed in `pairing_and_classes.txt` is a lag-2 run with phase 0).
Limitations as stated for the design (PIE in one process, emulated fixed latency, two scenarios).

**Review of v2's network conditions (user review 2026-10-04; result and disclosures kept).** Were the lag differences
in 5 of 16 sessions a reporting or configuration artefact under equivalent conditions, or a real mismatch?
(`evaluation-v2-a4b93f6/effective_conditions.txt`, `.json`):
- *Configured:* identical in every run — B60 `{enabled, 60 ms min = max, 0 % loss, target Any}` in all 256 B60 runs,
  disabled in all 256 B0 runs. The bridge at a4b93f6 did not read back the net drivers' settings in effect.
- *Effective:* the emulated latency is real time, while the game advances a fixed 1/60 s per frame and the engine does
  not wait in fixed-step mode (`UEngine::UpdateTimeAndHandleMaxTickRate`), so the latency in simulation frames is 60 ms /
  the editor's real ms per frame. Per session and side (B60, frames 100-470): from 13.53 to 16.79 ms per frame, i.e.
  3.57-4.44 frames of latency; e.g. s03 reference 15.30 ms (3.92 frames), target 14.96 ms (4.01); s15 reference 15.02
  (4.00), target 14.84 (4.04). The lag class follows it: lag 4 runs averaged 14.38 ms per frame, lag 3 15.32, and the 2
  lag-2 runs 23.6 and 25.9 ms (a slowed session).
- **Conclusion: a real mismatch of effective conditions**, not reporting: the reference and target editors of a
  session ran at different real-time rates and so saw different latencies in simulation frames — in the 5 sessions most
  visibly, and in principle in every run. v2's result therefore cannot alone establish equivalence under the declared
  matched conditions. It is kept with this disclosure; no session is dropped from it.

**Protocol v3** (`procedures/d12-protocol-v3.json`, `scripts/acceptance/d12_protocol_v3.py`; development
`D:/ALSRecon/evidence/deviations/D-12/v3-development/`). v2's analysis and sample, with:
- **Condition setup:** every run of parts A and B paced to 60 frames per real-time second (bridge timeline option
  `pace_hz`), so 60 ms is the same 3.6 simulation frames for both editors.
- **Condition verification, per run:** configured emulation as declared; the packet simulation settings in effect,
  read from every play world's net driver at the run start (`net_effective`), equal `(PktLagMin=60,PktLagMax=60)` at B60
  and the defaults `()` at B0; paced at 60 Hz; real-time frame intervals of the measured window (A frames 20-330, B
  frames 90-480) with mean in [16.5, 16.9] ms and none above 25 ms. A run whose conditions are not verified is invalid
  and listed; validity rules as v2 (sessions without enough valid runs are not usable; fewer than 12 usable sessions:
  INCONCLUSIVE).
- **One endpoint added** (the v2 review found it missing): `phase_early`, the frequency of early turns (phase <= -1),
  equivalence, Newcombe interval, margin 0.30 (the phase endpoints' 5 ms bound on mean turn timing; not taken from any
  result). Evaluate also lists every early-turn run and every run whose lag is not the condition's development lag.
- Development (`pacing_check.txt`, `develop_v3.txt`): 8 paced B60 runs (4 per side) — lag 3 in all, 16.68-16.75 ms per
  frame, effective settings `(PktLagMin=60,PktLagMax=60)` in both worlds; one reference run had a 45 ms frame and is
  flagged as designed; A and B0 runs verified. Reference-versus-reference stability with the v3 endpoints: paired PASS
  0.999, mixed PASS 0.90 / FAIL 0, injected regressions FAIL 1.0; `phase_early` PASS 1.0 in every ref-vs-ref variant and
  FAIL 0.97 (B0) / 1.0 (B60) when the target turns one frame earlier in every on-time run. Gate tests `D12V3Conditions`;
  mutants "D-12 v3: …".
- A fresh, independent evaluation set under v3 decides D-12 acceptance; v2's set is kept, not merged and not pruned.

**Early-turn and two-frame-lag outcomes of v2's set, reported separately** (`early_turn_and_lag2.txt`):

| Outcome | B0 reference / target | B60 reference / target | Runs |
|---|---|---|---|
| Early turn (phase -1) | 0 / 0 of 128 | 2 / 5 of 128 (0.016 / 0.039) | reference s12.5 (lag 4), s13.8 (lag 3); target s05.3, s10.4, s11.2, s13.1, s15.3 (lag 4) |
| Two-frame lag (lag 2) | 0 / 0 | 0 / 2 (0.016) | target s06.8 (phase 0), s13.6 (phase 2); real time 23.6 / 25.9 ms per frame |

Which predefined v2 endpoints detect them:
- *Early-turn frequency:* no v2 endpoint. `phase_late` counts an early turn as not late, so it detects a shift from late
  to early, not from on-time to early; the class counts report it. v3 adds `phase_early`.
- *Early-turn impact:* the proxy's mean aligned yaw error is a function of the phase (6.707 deg at phase -1, 7.027 at 0,
  7.346 at 1, 7.665 at 2, on both sides); `yaw_err_mean_aligned_deg` (margin 1 deg) bounds it, but an early turn moves
  it by 0.32 deg per run, so this endpoint cannot detect a change in early-turn frequency alone. Position error
  (`err_pos_aligned_p95_cm`) includes these runs where their lag class is shared in the session (all except target
  s11.2, whose session's reference runs were all lag 3).
- *Two-frame-lag frequency:* `lag_frames` (session-paired mean, margin 0.5 frame): one lag-2 run among 8 moves a
  session's mean by 0.125 frame, so only a frequent shift is detected; the class counts report it.
- *Two-frame-lag impact:* the lag-2 runs enter `lag_frames` and the Newcombe endpoints (`phase_worst`, `any_snap`,
  `failed_to_recover`); their lag class is shared with no reference run of their session, so the stratified B60
  endpoints (late phase, position and yaw error, convergence, persistent offsets, correction) do not use them. Their
  cause was condition (a slowed session: 2.3-2.5 frames of latency), which v3 verifies: such a run is invalid there and
  listed.

**Protocol v3 result at revision 71d60e7 (R4): PASS** (bridge `07f9b6103e9f0da3`; evaluation set
`D:/ALSRecon/evidence/deviations/D-12/evaluation-v3-71d60e7/`: `MANIFEST.json` written 2026-10-04 12:07:55 before the
first run, protocol sha256 `c712484a…`, script `c62f695d…`; identity verified before the manifest and before each of the
16 sessions; 12:09-15:18; `evaluate.txt`, `evaluation.json`). Part A: 15 valid runs per side, all 225 reference x target
comparisons identical. Part B: all 40 endpoints PASS over 14 usable sessions, e.g. late-turn frequency D = +0.008
[-0.094, 0.109] (B0) and +0.042 [-0.053, 0.137] (B60), margin 0.30; early-turn and worst-turn frequency D = 0.0
[-0.041, 0.041]; lag D = 0.0 [0.0, 0.0] (simulated proxy) and -0.003 [-0.030, 0.024] (owning client, B60); aligned
position error p95 +0.017 cm [-0.027, 0.061] (B60), margin 0.5; owning-client correction +0.009 [-0.007, 0.025]. The
D-12 timelines are byte-identical at R5 (§ Footsteps: first-render race). Reported with it:
- **Conditions not verified: 51 of 544 runs** (reference 14: A 1, B0 5, B60 8; target 37: A 1, B0 16, B60 20), each
  listed in `evaluation.json` with its reason. 30 of the 37 target runs are from sessions s00 and s06, in which the
  target editor did not hold 60 frames per second (B runs: mean 16.88-17.56 ms per frame, 67-219 frames above 16.9 ms
  in the measured window, against a median of 8 and a 95th percentile of 35 in all other runs) while the reference runs
  interleaved with them did; the cause is not established (both editors restarted and identity-verified before each
  session; nothing else recorded differs). Under the predeclared rule s00 and s06 are not usable for part B; the other
  21 unverified runs are single long frames or transient slowdowns on either side. The rule is the same for both sides
  and was fixed before the set; no run or session was removed by hand.
- **Outcome classes under matched conditions:** B0 every run lag -1, phase 0 or 1 on both sides; B60 every valid run
  lag 3 and phase 0 or 1 on both sides (reference 76 / 44, target 64 / 44). The early turns (phase -1) and the
  two-frames-late turns (phase 2) of v2's set did not occur, nor lag 2 or 4: with both editors at the same real-time
  rate, the classes that varied with it in v2 are gone. The owning client's lag was -5 instead of -6 in one reference
  (s07) and one target (s02) B60 run.
- **Limitations:** PIE in one process; emulated fixed latency with no loss or jitter; two scenarios; the real-time
  pacing that equalises the latency in frames is itself a test condition (60 Hz), not a property of shipped play.

