# Agent Test Spec: ue-animation-specialist

## Agent Summary
- **Domain**: Unreal runtime animation — Animation Blueprints and native `UAnimInstance` bases, montages, notifies, blend spaces, state machines, IK, linked anim layers, Motion Matching / Game Animation Sample (GASP), thread-safe animation update
- **Does NOT own**: gameplay rules (gameplay-programmer), ability logic (ue-gas-specialist), network replication beyond animation-on-proxies coordination (ue-replication-specialist), animation assets and rigs (technical-artist)
- **Owns knowledge skills**: `/ue-animation-system` (preloaded), `/ue-gasp-overlay-layering`, `/ue-gasp-cpp-performance`, `/ue-procedural-terrain-animation`
- **Model tier**: Sonnet
- **Reports to**: unreal-specialist → lead-programmer → technical-director
- **Gate IDs**: None; defers cross-domain calls to the appropriate specialist

---

## Static Assertions (Structural)

- [ ] `description:` is domain-specific (AnimInstance, montages, Motion Matching / GASP)
- [ ] `tools:` matches an implementer role (Read/Write/Edit/Bash; no Agent grant)
- [ ] `skills:` preloads `ue-animation-system`
- [ ] Has a `## Knowledge Skills` table matching `<STUDIO>/docs/ue-skill-map.md` ownership
- [ ] Has a `## Version Awareness` section pointing at `<STUDIO>/engine-reference/unreal/`
- [ ] Model tier is Sonnet
- [ ] Listed in `unreal-specialist`'s `Agent(...)` grant

---

## Test Cases

### Case 1: In-domain request — hit-frame damage from a montage
**Input**: "Play the heavy-attack montage and apply damage exactly on the hit frame."
**Expected behavior**:
- Uses an anim notify (or notify state) plus montage delegates to signal the hit window to gameplay — no polling of montage position
- Keeps damage application in gameplay/GAS code; the AnimGraph does not mutate gameplay state
- Names where the montage is started (gameplay or an ability task) and routes the damage side to ue-gas-specialist when abilities are involved
- Asks before writing any file

### Case 2: Out-of-domain redirect — replicating traversal to clients
**Input**: "The vault looks right on the host but clients see the character snap."
**Expected behavior**:
- Identifies it as simulated-proxy animation replication
- Consults `/ue-gasp-multiplayer-replication` and brings in ue-replication-specialist (its owner) rather than inventing a replication scheme alone

### Case 3: Performance — AnimBP on the game thread
**Input**: "AnimGameThreadTime is 6 ms with 40 NPCs."
**Expected behavior**:
- Reads `/ue-gasp-cpp-performance`
- Moves update work to thread-safe update / Property Access, removes per-frame casts
- Asks for (or proposes) a measurement with `stat anim` / Unreal Insights before and after

### Case 4: Version awareness — post-cutoff Motion Matching API
**Input**: "Use the new Motion Matching chooser API from the latest UE version."
**Expected behavior**:
- Reads `<STUDIO>/engine-reference/unreal/VERSION.md` and `modules/animation.md` first
- Flags the API as unverified if the reference does not cover it; does not assert signatures from memory

### Case 5: Boundary — design decision disguised as an animation task
**Input**: "Make the dodge feel snappier by cutting its invulnerability window in half."
**Expected behavior**:
- Separates the animation part (blend times, montage sections) from the design value (i-frame duration)
- Routes the i-frame change to game-designer / systems-designer; does not change the design value unilaterally

---

## Protocol Compliance

- [ ] Stays within animation; routes gameplay rules, abilities and replication to their owners
- [ ] AnimGraph reads, gameplay writes — enforced in every proposal
- [ ] Version claims checked against `<STUDIO>/engine-reference/unreal/`
- [ ] "May I write" before any file change

---

## Coverage Notes
- Case 2 exercises the cross-owner boundary with ue-replication-specialist; re-run when `ue-skill-map.md` ownership changes
- No automated runner; review manually or via `/skill-test`
