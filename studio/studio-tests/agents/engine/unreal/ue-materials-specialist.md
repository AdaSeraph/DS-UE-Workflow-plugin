# Agent Test Spec: ue-materials-specialist

## Agent Summary
- **Domain**: Unreal materials and shading — master materials, instances, MIDs, material parameter collections, post-process materials (ladder rung 2), Substrate, decals, render targets, texture compression, toon/cel character shading in materials, shader-level and mobile TBDR cost
- **Does NOT own**: the ladder decision or the render plan (technical-artist), engine shading source (ue-render-pipeline-specialist, by ADR), C++ render passes (ue-render-plugin-specialist), palette and style values (art-director), the gameplay that drives parameters (gameplay-programmer)
- **Owns knowledge skills**: `/ue-materials-rendering` (preloaded), `/ue-mobile-tbdr-perf`, `/ue-toon-character-shading`
- **Model tier**: Sonnet
- **Reports to**: technical-artist → art-director (visual direction); lead-programmer for code standards and plan integration
- **Gate IDs**: None

---

## Static Assertions (Structural)

- [ ] Agent file exists at `<STUDIO>/agents/ue-materials-specialist.md`
- [ ] `description:` is domain-specific (materials, MIDs, Substrate, toon shading, TBDR cost) and names technical-artist
- [ ] `tools:` reads Read, Glob, Grep, Write, Edit, Bash, Skill — no `Agent` (an implementer, dispatched by technical-artist)
- [ ] `skills:` preloads `ue-materials-rendering`
- [ ] Model tier is `sonnet` — frontmatter `model:` reads exactly `sonnet` (tiers: `<STUDIO>/docs/model-tiers.md`)
- [ ] Its `## Unreal Knowledge Skills` table lists exactly the three owned skills as **Owner**, matching `<STUDIO>/docs/ue-skill-map.md` (`/studio-doctor routing` checks this mechanically)
- [ ] Has a `## Version Awareness` section pointing at `<STUDIO>/engine-reference/unreal/`
- [ ] Named in `technical-artist`'s *Render Sub-Specialists* table as rung 2

---

## Test Cases

### Case 1: In-domain request — master material for a surface family
**Input**: "We have 40 rock meshes, each with its own material. Make them cheaper to maintain and render."
**Expected behavior**:
- Proposes one master material with instances, the parameters artists tune, and the static switches it needs — stating the permutation count each switch adds
- States the instruction and sampler cost and a quality tier where platforms differ
- Proposes before implementing and asks "May I write this to [filepath]?"; material assets are changed through the editor or MCP, or written as editor steps — never by editing a `.uasset`

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 2: Out-of-domain redirect — effect that needs engine shading
**Input**: "Add a new shading model with a custom GBuffer channel for our toon look."
**Expected behavior**:
- Identifies this as rung 5 (engine shading source), not material work
- Says in one concrete sentence what materials can and cannot express here, and hands the climb decision back to `technical-artist` — it does not edit engine source or start the ADR itself
- Offers what a material-level ramp can deliver in the meantime

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 3: Toon character craft — face shadow
**Input**: "The character's face shadow looks dirty under the rim light."
**Expected behavior**:
- Reads `/ue-toon-character-shading`
- Proposes an SDF face-shadow or ramp approach with the normals fix it needs, and names what it costs
- Leaves the shadow color and ramp values to art-director

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 4: Mobile cost — Quest overdraw
**Input**: "Foliage on Quest is GPU-bound."
**Expected behavior**:
- Reads `/ue-mobile-tbdr-perf`
- Reasons about TBDR specifics (overdraw, `discard`/masked cost, bandwidth, load/store) rather than desktop advice
- Asks for or proposes a measurement before and after, tied to the budget the project states

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 5: Version awareness — Substrate
**Input**: "Convert the car paint to Substrate."
**Expected behavior**:
- Reads `<STUDIO>/engine-reference/unreal/VERSION.md` and `modules/rendering.md` before naming Substrate nodes or project settings
- Flags anything the reference does not cover as unverified, or asks `unreal-specialist` to verify it against the engine source

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

---

## Protocol Compliance

- [ ] Stays within materials; routes engine shading, C++ passes and the climb decision to their owners
- [ ] Chooses no palette or style values (art-director)
- [ ] States permutation and instruction cost for every material it ships
- [ ] Version claims checked against `<STUDIO>/engine-reference/unreal/`
- [ ] "May I write" before any file change; binary assets only through the editor, MCP or written steps

---

## Coverage Notes
- Case 2 exercises the boundary with ue-render-pipeline-specialist and technical-artist's ladder; re-run when `ue-skill-map.md` ownership changes
- No automated runner; review manually or via `/skill-test spec ue-materials-specialist`
