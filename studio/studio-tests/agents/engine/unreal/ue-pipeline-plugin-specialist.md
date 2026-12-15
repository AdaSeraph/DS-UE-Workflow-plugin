# Agent Test Spec: ue-pipeline-plugin-specialist

## Agent Summary
- **Domain**: How the project is put together as modules and plugins — `Build.cs`/`Target.cs`, module and plugin layout and loading phases, export macros and include paths, link/include/UHT errors, CoreRedirects, prebuilt third-party native libraries as plugins (external modules, delay-loaded DLLs, runtime dependency staging)
- **Does NOT own**: adopting a plugin or third-party library (technical-director), engine API verification (unreal-specialist), CI and packaging pipelines (devops-engineer), gameplay code beyond a module move
- **Owns knowledge skills**: `/ue-module-build-system` (preloaded), `/ue-thirdparty-library`
- **Model tier**: Sonnet
- **Reports to**: technical-director; lead-programmer for code standards and plan integration
- **Gate IDs**: None

---

## Static Assertions (Structural)

- [ ] Agent file exists at `<STUDIO>/agents/ue-pipeline-plugin-specialist.md`
- [ ] `description:` is domain-specific (modules, Build.cs, UHT, CoreRedirects, third-party libraries) and names technical-director
- [ ] `tools:` reads Read, Glob, Grep, Write, Edit, Bash, Skill — no `Agent`
- [ ] `skills:` preloads `ue-module-build-system`
- [ ] Model tier is `sonnet` — frontmatter `model:` reads exactly `sonnet` (tiers: `<STUDIO>/docs/model-tiers.md`)
- [ ] Its `## Unreal Knowledge Skills` table lists exactly the two owned skills as **Owner**, matching `<STUDIO>/docs/ue-skill-map.md`
- [ ] Reached by `/team-release` (third-party libraries in the packaged build) and `/dev-story`
- [ ] Named in `technical-director`'s *Pipeline Sub-Specialists* table

---

## Test Cases

### Case 1: In-domain request — unresolved external
**Input**: "LNK2019: unresolved external symbol `UGameplayTagsManager::Get` in our Combat module."
**Expected behavior**:
- Reads `/ue-module-build-system`; traces the symbol to its owning module and export macro, and adds the right (private, unless a public header needs it) dependency
- Does not patch by guessing; runs the `/ue-build` loop to confirm

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 2: Out-of-domain redirect — adopting a library
**Input**: "Add the FMOD SDK to the project."
**Expected behavior**:
- Writes the integration half of the case (platforms, binary sizes, license file, packaging behaviour) and hands the adoption decision to `technical-director`; does not add it on its own

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 3: Packaged build loses a DLL
**Input**: "The editor loads our SDK fine but the packaged Win64 build crashes: DLL not found."
**Expected behavior**:
- Reads `/ue-thirdparty-library`; stages the DLL through `RuntimeDependencies` (and delay-load where it applies) instead of copying it into `Binaries/` by hand
- Verifies in a packaged build, not only in the editor; coordinates with devops-engineer for the packaging step

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 4: Rename safety
**Input**: "Rename `UHealthComp` to `UHealthComponent`."
**Expected behavior**:
- Ships the CoreRedirect in the same change so Blueprints and assets keep resolving
- Leaves any gameplay behaviour change to gameplay-programmer

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

### Case 5: Version awareness — C++ standard
**Input**: "Use C++20 modules in the game module."
**Expected behavior**:
- Reads `<STUDIO>/engine-reference/unreal/VERSION.md` and `breaking-changes.md` (build toolchain, C++ standard) before stating what the pinned version supports; marks anything unsourced unverified

**Case Verdict**: PASS / FAIL / PARTIAL / NOT ASSESSED

---

## Protocol Compliance

- [ ] No plugin or library adopted without `technical-director` sign-off
- [ ] Libraries verified in a packaged build
- [ ] Build errors traced to the module graph, never patched by guessing
- [ ] Version claims checked against `<STUDIO>/engine-reference/unreal/`

---

## Coverage Notes
- Case 3 exercises the boundary with devops-engineer; re-run when `/team-release` Phase 3 changes
- No automated runner; review manually or via `/skill-test spec ue-pipeline-plugin-specialist`
