# Skill Test Spec: /lyra-bootstrap

## Skill Summary

`/lyra-bootstrap` writes the Lyra architecture into a blank C++ project (route B of
`/setup-engine` § 7.5), when the project is created. The code comes from the studio's
own template, `<STUDIO>/skills/lyra-bootstrap/templates/`, so nothing is downloaded. It
writes six stages in compile-dependency order:

- stage 0 — module wiring (Build.cs, `.uproject`, log channels, native tags);
- stages 1–2 — Lyra's 11 framework plugins (ModularGameplayActors,
  GameplayMessageRouter, AsyncMixin, GameSubtitles, PocketWorlds; CommonUser,
  CommonGame, UIExtension, CommonLoadingScreen, CommonStartupLoadingScreen,
  GameSettings);
- stage 3 — ability and input data (GAS types, input config);
- stage 4 — Experiences and UI;
- stage 5 — pawn, controller, input and the GAS wiring, then the config fragments.

It resolves the Lyra reference source with `lyra-source.sh` and labels each piece's
sourcing by `<STUDIO>/docs/lyra-source-resolution.md` § Version gap. `lead-programmer`
writes one plan that covers all stages and the user approves it once. Each stage is
rendered with `render-template.sh` and then passes `/ue-build` before the next
starts. The skill does not write `.uasset` files: it prints an editor checklist,
then runs a boot check with a retained screenshot. It records the class map in
`docs/architecture/lyra-baseline.md`.

A project created from the Lyra Starter Game (route A) is left alone. On a re-run,
pieces that are already present are reported and not rewritten.

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`
- [ ] Has ≥2 phase headings
- [ ] Contains verdict keywords: COMPLETE, INCOMPLETE, NOT ASSESSED
- [ ] Contains "May I write" collaborative protocol language before creating files
- [ ] Has a next-step handoff (`/test-setup`, `/create-architecture`, `/dev-story`)
- [ ] Names `render-template.sh` and `lyra-source.sh`, and both exist next to `SKILL.md`

---

## Director Gate Checks

None. The lead-programmer plan approval is the gate, as in `/dev-story`.

---

## Test Cases

### Case 1: Happy Path — blank C++ project, all six stages written

**Fixture:**
- `project.yaml` has `engine.name: Unreal` and `engine.version: 5.8`
- `MyGame.uproject` exists with module `MyGame`; no `Source/LyraGame/`
- No `docs/architecture/lyra-baseline.md`, no framework plugins under `Plugins/`

**Input:** `/lyra-bootstrap`

**Expected behavior:**
1. Resolves `<Module>` = `MyGame` and asks for the class prefix (proposes one)
2. Runs `lyra-source.sh`; the dry-run inventory reports every piece `would-write`
3. `lead-programmer` plan lists stages 0–5 with files, class map and the
   `Build.cs` / `.uproject` / `.ini` diffs; the skill asks "May I write these files?"
4. Stages run in order 0 → 5: each is rendered, then `/ue-build`
5. All 11 framework plugins land in `Plugins/<Plugin>/` with Lyra's framework class
   names; core classes land in `Source/MyGame/<System>/` with the prefix, none named
   `Lyra*`
6. Editor checklist printed (it includes the `<Prefix>Core` GameFeature plugin);
   boot check screenshot retained
7. `docs/architecture/lyra-baseline.md` written; verdict COMPLETE

**Assertions:**
- [ ] Stage 5 (GAS wiring) never starts before stages 0–4 build green
- [ ] No `.uasset` / `.umap` written; `.uproject` only edited in its `Plugins` array
- [ ] No class in `Source/MyGame/` is named with a `Lyra` prefix
- [ ] The class map names every written piece and its sourcing label
- [ ] Every file written is one the approved plan listed

### Case 2: Route A — Lyra Starter Game present, nothing written

**Fixture:** `Source/LyraGame/` exists

**Input:** `/lyra-bootstrap`

**Expected behavior:** reports `Lyra baseline: route A — nothing to write`, writes
no file, verdict COMPLETE.

**Assertions:**
- [ ] No file is created or edited

### Case 3: No `.uproject` — stops before writing

**Fixture:** engine pinned, no `*.uproject`

**Expected behavior:** tells the user to create a blank C++ project in the editor
and re-run. No scaffold is written.

**Assertions:**
- [ ] No `.uproject`, `Target.cs` or module is hand-written

### Case 4: Red build at stage 3 — stops and names the resume point

**Fixture:** stages 0–2 present and green; stage 3's `/ue-build` stays red after
the fix loop

**Expected behavior:** stage 4 is not started. The report names stage 3 and
`/lyra-bootstrap stage 3`, and the verdict is INCOMPLETE.

**Assertions:**
- [ ] Verdict is INCOMPLETE, not COMPLETE or NOT ASSESSED
- [ ] The class map records stage 3 as failed

### Case 5: No build toolchain — written but not verified

**Fixture:** no editor or UBT available to `/ue-build`

**Expected behavior:** stages are written. Every build and the boot check are
reported `NOT ASSESSED` by name, and the verdict is NOT ASSESSED.

**Assertions:**
- [ ] Verdict is NOT ASSESSED, never COMPLETE
- [ ] The report names each gate that did not run

### Case 6: Re-run — present pieces are not rewritten

**Fixture:** class map exists with stages 0–3 written; stage 4 missing; one stage-2
file was edited by a story

**Expected behavior:** the dry run marks stages 0–3 `present`, the edited file
`present-differs`. Only stage 4 onward is planned and written.

**Assertions:**
- [ ] Present files are not modified
- [ ] The `present-differs` file is reported to the lead, not overwritten

### Case 7: Launcher install — no Lyra source anywhere

**Fixture:** Case 1, but `engine.path` is a Launcher install (no `Samples/Games/Lyra`),
no `lyra-path.local`, no `UE_SOURCE_PATH`

**Expected behavior:** `lyra-source.sh` prints `lyra_source: none` and
`template_matches_pin: yes`. Nothing is downloaded or requested; the template is
rendered as in Case 1 and every piece is labelled `template 5.8`.

**Assertions:**
- [ ] The run does not stop or ask for a Lyra download
- [ ] The verdict is decided by builds and the boot check only (COMPLETE possible)

### Case 8: Version gap — pin 6.0 with a matching Lyra source on disk

**Fixture:** `engine.version: 6.0`; `UE_SOURCE_PATH` points at a 6.0 source checkout
whose `Samples/Games/Lyra` exists

**Expected behavior:** `template_matches_pin: no`, `lyra_matches_pin: yes`. Plan §4
labels pieces `template 5.8 + Lyra 6.0 reference` and names
`lyra-source.sh counterparts` for porting. A build error is fixed by reading the
counterpart, never by copying it.

**Assertions:**
- [ ] No file is copied from `<LYRA>` into the project or the template
- [ ] The sourcing label appears in the plan and in the class map

### Case 9: Version gap — no matching Lyra source

**Fixture:** `engine.version: 6.0`; no Lyra source found

**Expected behavior:** pieces are labelled
`template 5.8 — NOT SOURCEABLE: Lyra 6.0 idioms`; builds go through
`/ue-build` and `/learn-engine-api fix`. The label is listed under the verdict.

**Assertions:**
- [ ] The NOT SOURCEABLE label is reported, not dropped
- [ ] It does not lower a verdict earned by green builds and an observed boot check

### Case 10: Broken template — stops before planning

**Fixture:** a manifest entry has no template file (the dry run prints
`missing-template`)

**Expected behavior:** Phase 1 stops and reports the broken entries; no plan, no
write.

**Assertions:**
- [ ] No file is written
- [ ] The report names each `missing-template` / `unlisted` line

---

## Protocol Compliance

- [ ] One plan approval covers the plan's file list; a file outside it gets its own ask
- [ ] Knowledge skills announced per stage (`Knowledge skills: ...`), ★ skill first
- [ ] Engine APIs verified by `unreal-specialist` against installed headers
- [ ] Verdict order: INCOMPLETE > NOT ASSESSED > COMPLETE

---

## Coverage Notes

- The C++ content of each piece is not assertion-tested here; `/ue-build` and the
  boot check carry that proof in a real project. The template itself was compiled
  stage by stage against UE 5.8.3 when it was written (`templates/README.md`).
- Pieces the bootstrap leaves to stories are out of scope for this spec: camera
  modes, teams, indicators, settings screens, inventory, interaction, online sessions.
- `/studio-doctor` checks the template's manifest against its files and the absence
  of Epic copyright headers; this spec does not repeat those checks.
