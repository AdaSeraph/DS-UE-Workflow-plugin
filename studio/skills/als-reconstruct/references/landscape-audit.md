# Landscape audit (L_Als_Playground)

User decision, 2026-10-02: raw landscape height samples may be declared as input data. The Landscape objects and
configuration are reconstructed; no source Landscape asset or level package is copied. Weightmaps and any other
landscape data are audited separately and are not covered by the height-data exception. This file is that audit.

The pinned level has one landscape, `Landscape_1`, in an external actor package
(`/ALS/__ExternalActors__/ALSExtras/Levels/L_Als_Playground/6/1M/QANRV1DKUZU5WS7DDI7WVL`). It also has one
`LandscapeGizmoActiveActor_1`, an editor gizmo whose `SampledHeight` holds 16384 vectors, all zero. That actor is
rebuilt from its recorded values like any other actor.

## The declared input: height samples

`<STUDIO>/tools/als-reconstruction/inputs/extracted-inputs.json` records the declared height input, and
`bootstrap_project.py make-bundle` copies it into the acceptance bundle.

| Field | Value |
|---|---|
| File | `landscape/L_Als_Playground/Landscape_1.Layer.r16` |
| sha256 / sha1 | `7a89b270c6d04f5e59f8551f46ad8ed390baa23163c9018f51c84552e63e654d` / `79b31e28d07fe76befd962625cb2efc7dda6996a` |
| Origin | Pinned ALS b754d6f, `/ALS/ALSExtras/Levels/L_Als_Playground`, `Landscape_1`, edit layer `Layer`. Read in the Reference editor (UE 5.8.3) with `FLandscapeEditDataInterface::GetHeightDataFast` over the landscape extent `[0, 0, 126, 126]` (`ALSBridgeLevels.cpp` `ExportLandscape`). |
| Dimensions | 127 × 127 samples (126 × 126 quads, 2 × 2 components of 63 quads, one section each) |
| Precision | uint16, little-endian, row-major with X varying fastest; raw landscape height units, no other channel |
| Interpretation | local Z = (h − 32768) / 128 (`LANDSCAPE_ZSCALE`, `MidValue`; `LandscapeDataAccess.h`). Sample (x, y) is vertex (x, y). World = actor location (−1000, 1000, 50) + scale (16, 16, 16) × (x, y, local Z), no rotation. |
| Value range | 32059 … 33632, which is world Z −38.625 … 158.0 cm |
| Used by | `ALandscape::Import` into the edit layer (`ALSBridgeLevels.cpp` `BuildLandscape`) |

## What else the landscape holds, and what the reconstruction does with it

Reference = the pinned level opened in the Reference editor (after load). Target = the rebuilt level after reload.
Sources: `D:/ALSRecon/evidence/landscape_audit/` (`audit_textures_20261002.json`, `experiment_*`), the verify exports,
and `landscape_audit.py`.

| Data | Reference | Target | How it is handled |
|---|---|---|---|
| Edit layers | 1, `Layer` | 1, `Layer` | Name compared. GUID recorded, not compared (identity: Import creates the layer and keys per-component data by it; no API re-keys that data) |
| Heights in the edit layer | sha1 79b31e28… | identical | Declared input, compared by hash |
| Heights in the final and edit-layer heightmap textures | 16129 / 16129 vertices equal the edit layer | identical | Compared, per texture role (`heights_sha1`) |
| Weightmaps / paint layers | 0 allocations (per layer and final) | 0 | Compared (`weightmap_allocations`, per layer and final). There is nothing to reconstruct |
| Target layers | `__LANDSCAPE_VISIBILITY__` (engine layer info) | same | Compared |
| Holes (visibility weightmap) | none (0 allocations) | none | Covered by the allocation count |
| Normals in the heightmap textures (mip 0) | persisted by the pinned level (471 of 508 outer-edge texels and 2 interior texels differ from what 5.8.3 Import derives; the 2 interior ones stored from an earlier height state) | the recorded normals, written by the builder after Import (`ApplyRecordedHeightmapTexels`) | **D-10 repaired** 2026-10-03: compared per texel, both roles; any difference is a FAIL |
| Lower mips of the heightmaps (mips 1-7; LOD n renders mip n up to LOD 5) | persisted by the pinned level (5.8.3 would derive other edge normals in mips 1-5, 2 mip 2 heights one unit apart, other mips 6-7) | the recorded heights and normals of every texel, written by the builder | **D-10 repaired**: compared per texel in every mip, rendered or not; any difference is a FAIL |
| Texture settings written by the engine | final: none; edit layer: `OodleTextureSdkVersion` 2.9.14, `CompressionQuality` TCQ_Highest | the builder sets the recorded values after Import | **Fixed** 2026-10-03 (were 2.9.16 / TCQ_Highest on both): compared per role; any difference is a FAIL |
| Other texture settings and source shape (size, mips, format, compression, LOD group, sRGB, address) | — | equal | Compared in every component that references the texture |
| Landscape components (4) | `CastShadow`, `bCastFarShadow`, LOD index map, `HeightmapScaleBias`, `WeightmapScaleBias`, `CachedLocalBox`, `MipToMipMaxDeltas`, `PhysicalMaterialHash`, sections | equal | Compared per section base |
| Collision components (4) | `CollisionHash`, `CollisionSizeQuads`, `CollisionScale`, `CookedPhysicalMaterials`, `CachedLocalBox` | equal | Compared per section base. Collision is built from the heights, so it is identical |
| Generated material instances (6 per side) | parent `MI_Als_Landscape`, static permutation, referenced texture GUIDs, heightmap parameter | equal | Compared through the components' `MaterialInstances` (content, not names) |
| Actor values | `TargetDisplayOrderList ("","DataLayer__")`, grid-size naming flag unset, no reimport layer | set to the recorded values after Import | Compared (`actor_values`). Spawning and Import write their own values; the builder sets the recorded ones |
| Landscape settings | component size 63, 1 subsection, GUID C5AB7225…, material `MI_Als_Landscape`, extent, scale | equal | Compared |
| Object identities | `MapBuildDataId`, `HeightfieldGuid`, component pairing refs, attachment | new | Not compared, listed with the reason in the recipe's `not_rebuilt` |
| Navigation | RecastNavMesh, 4 active tiles | 4 | Compared (`navmesh`) |

## Result

- The landscape configuration, objects and heightmap data are rebuilt and compared exactly; the playground level is
  PASS with no exception (D-10 repaired 2026-10-03: the recorded normals and mips are written through the bridge and
  survive reload, derived-data rebuild and cooking; `deviations.md` § D-10).
- Weightmaps: none exist. Taken from the source as data: the heights (declared input) and the heightmap texels the
  recipe records per field (normals of every mip 0 texel; heights and normals of every lower-mip texel), written through
  the texture source API; no package, serialized object or byte range is copied.
