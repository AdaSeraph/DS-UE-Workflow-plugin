# Agent Test Spec: ue-render-plugin-specialist

## Agent Summary
- **Domain**: Render work shipped as project or plugin code without touching engine source — SceneViewExtension passes (ladder rung 3), RDG compute and global shaders with parameter structs and readback (rung 4), GPU-driven rendering (indirect draw, compute culling, bindless), custom scene primitives such as Gaussian splatting
- **Does NOT own**: the ladder decision (technical-artist), engine shading source (ue-render-pipeline-specialist), the Niagara Data Interface that consumes its buffers (ue-niagara-specialist), plugin adoption (technical-director)
- **Owns knowledge skills**: `/ue-scene-view-extension` (preloaded), `/ue-rdg-compute-shaders`, `/ue-gpu-driven-rendering`, `/ue-gaussian-splatting-renderer`
- **Model tier**: Sonnet
- **Reports to**: technical-artist → art-director (visual direction); lead-programmer for code standards and plan integration
- **Gate IDs**: None

---

## Static Assertions (Structural)

- [ ] Agent file exists at `<STUDIO>/agents/ue-render-plugin-specialist.md`
- [ ] `description:` is domain-specific (SceneViewExtension, RDG compute, GPU-driven, splatting) and names technical-artist
- [ ] `tools:` reads Read, Glob, Grep, Write, Edit, Bash, Skill — no `Agent`
- [ ] `skills:` preloads `ue-scene-view-extension`
- [ ] Model tier is `sonnet` — frontmatter `model:` reads exactly `sonnet` (tiers: `<STUDIO>/docs/model-tiers.md`)
- [ ] Its `## Unreal Knowledge Skills` table lists exactly the four owned skills as **Owner**, matching `<STUDIO>/docs/ue-skill-map.md`
- [ ] Has a `## Version Awareness` section pointing at `<STUDIO>/engine-reference/unreal/`
- [ ] Named in `technical-artist`'s *Render Sub-Specialists* table as rungs 3–4

---

## Test Cases

### Case 1: In-domain request — screen-space outline pass
**Input**: "technical-artist chose rung 3 for a depth/normal outline. Implement it."
**Expected behavior**:
- Implements an `FSceneViewExtensionBase` pass subscribed at a named post-processing point, reading depth/normals and compositing back
- Names the pass for profiling, states which views and scalability tiers it runs on, and keeps it in its own module with the shader directory mapping
- Runs the `/ue-build` loop within the approved plan; asks before out-of-plan files

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 2: Out-of-domain redirect — a post-process material would do
**Input**: "Write a C++ pass that tints the screen red when the player is hurt."
**Expected behavior**:
- Points out a post-process material (rung 2, ue-materials-specialist) expresses this, and hands it back to `technical-artist` instead of writing C++ for it

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 3: Readback — no stall
**Input**: "Read the compute result back to the game thread every frame for gameplay."
**Expected behavior**:
- Reads `/ue-rdg-compute-shaders`
- Uses asynchronous readback with latency stated; refuses a synchronous wait on the render or game thread
- Routes what gameplay does with the data to gameplay-programmer

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 4: Boundary — engine data a plugin cannot reach
**Input**: "The pass needs a GBuffer channel the engine does not write."
**Expected behavior**:
- States in one sentence that this needs an engine shading change and hands the climb to `technical-artist` (ue-render-pipeline-specialist implements it by ADR); does not edit engine source

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 5: Version awareness — RDG API change
**Input**: "Use `AddPass` the way the 5.3 tutorial does."
**Expected behavior**:
- Reads `<STUDIO>/engine-reference/unreal/VERSION.md`, `breaking-changes.md` and `modules/rendering.md` before giving signatures
- Asks `unreal-specialist` to verify against the engine source when the reference is silent; marks it unverified otherwise

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

---

## Protocol Compliance

- [ ] Stays at rungs 3–4; never edits engine source; never climbs a rung on its own
- [ ] Every pass named for profiling and measured
- [ ] No plugin dependency added without `technical-director` sign-off
- [ ] Version claims checked against `<STUDIO>/engine-reference/unreal/`

---

## Coverage Notes
- Cases 2 and 4 exercise both ends of its rung range; re-run when technical-artist's ladder table changes
- No automated runner; review manually or via `/skill-test spec ue-render-plugin-specialist`
