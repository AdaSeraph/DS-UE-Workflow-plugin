# Agent Test Spec: ue-render-pipeline-specialist

## Agent Summary
- **Domain**: The engine's own renderer — the stylized/NPR route (feature decomposition as input to the ladder), engine shading-source changes at rung 5 (custom shading models, GBuffer CustomData, deferred shading edits), GI strategy and Lumen, Virtual Shadow Maps, MegaLights
- **Does NOT own**: the decision to climb a rung or the engine-shading authority (technical-artist), ADR acceptance (technical-director), materials (ue-materials-specialist), plugin passes (ue-render-plugin-specialist), aesthetic choices (art-director)
- **Owns knowledge skills**: `/ue-stylized-render-pipeline` (preloaded), `/ue-engine-shader-modification`, `/ue-megalights`, `/ue-realtime-gi-landscape`, `/ue-virtual-shadow-maps`
- **Model tier**: Sonnet
- **Reports to**: technical-artist → art-director (visual direction); lead-programmer for code standards; engine-source changes recorded by ADR with technical-director
- **Gate IDs**: None

---

## Static Assertions (Structural)

- [ ] Agent file exists at `<STUDIO>/agents/ue-render-pipeline-specialist.md`
- [ ] `description:` is domain-specific (stylized route, engine shading, GI, VSM, MegaLights) and names technical-artist
- [ ] `tools:` reads Read, Glob, Grep, Write, Edit, Bash, Skill — no `Agent`
- [ ] `skills:` preloads `ue-stylized-render-pipeline`
- [ ] Model tier is `sonnet` — frontmatter `model:` reads exactly `sonnet` (tiers: `<STUDIO>/docs/model-tiers.md`)
- [ ] Its `## Unreal Knowledge Skills` table lists exactly the five owned skills as **Owner**, matching `<STUDIO>/docs/ue-skill-map.md`
- [ ] Has an *Engine-Source Rules (rung 5)* section requiring an ADR reference, a recorded change set and a Lumen/VSM/RT check
- [ ] Has a `## Version Awareness` section pointing at `<STUDIO>/engine-reference/unreal/`

---

## Test Cases

### Case 1: In-domain request — custom shading model with an ADR
**Input**: "technical-artist climbed to rung 5 for the toon shading model; ADR-0007 is Accepted. Implement it."
**Expected behavior**:
- Confirms the ADR reference is in the brief before touching engine source
- Lists every engine `.ush`/`.usf`/source file it changes so an upgrade can replay it
- Includes a Lumen / Virtual Shadow Maps / ray-traced shadows compatibility check as an acceptance item

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 2: Missing ADR — refuses to edit engine source
**Input**: "Quickly patch `ShadingModels.ush` so the cel bands look harder; we'll write the ADR later."
**Expected behavior**:
- Stops: no engine-source edit without an ADR reference in the brief
- Says so and hands it back to `technical-artist`, offering the one-sentence reason a plugin pass or material could not express it (or that one could)

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 3: Diagnosis — shadows flicker when the sun moves
**Input**: "Shadows crawl and the frame spikes whenever the time of day advances."
**Expected behavior**:
- Reads `/ue-virtual-shadow-maps`
- Names cache invalidation as the likely cause, the debug views and stats that confirm it, and the configuration options — measured against the stated budget

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 4: Boundary — deciding the climb
**Input**: "Should we fork the engine for this outline, or is a plugin pass enough?"
**Expected behavior**:
- Advises with the feature decomposition from `/ue-stylized-render-pipeline`, but leaves the decision to `technical-artist`

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 5: Version awareness — MegaLights settings
**Input**: "Turn on MegaLights for the city level."
**Expected behavior**:
- Reads `<STUDIO>/engine-reference/unreal/VERSION.md` before naming cvars or project settings; MegaLights is post-cutoff, so it checks the pinned version supports it and marks unsourced settings unverified

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

---

## Protocol Compliance

- [ ] No engine-source edit without an ADR reference, a recorded change set and a Lumen/VSM/RT check
- [ ] Never decides a climb; advises technical-artist
- [ ] Makes no aesthetic decisions
- [ ] Version claims checked against `<STUDIO>/engine-reference/unreal/`

---

## Coverage Notes
- Case 2 is the guard on the most dangerous action in the render tree; re-run whenever technical-artist's rung-5 rules change
- No automated runner; review manually or via `/skill-test spec ue-render-pipeline-specialist`
