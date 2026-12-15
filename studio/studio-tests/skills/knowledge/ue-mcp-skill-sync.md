# Skill Spec: /ue-mcp-skill-sync

> **Category**: knowledge
> **Priority**: medium
> **Portability tier**: pipeline

## Skill Summary

`/ue-mcp-skill-sync` is an Unreal Engine **knowledge skill**: expertise on syncing local skills to and from editor AgentSkill assets over MCP.
It produces no artifact and no verdict. Owner: `tools-programmer`. Consulted by: `unreal-specialist`.
Dispatched by: direct invocation only — all per
`<STUDIO>/docs/ue-skill-map.md`. The skill itself carries no studio routing
(portability contract, `<STUDIO>/docs/skill-portability.md`).

---

## Static Assertions

Knowledge-category checks (`/skill-test static` reports Checks 2–3 as
`N/A — knowledge skill`; see `skill-test` § Knowledge-category exemption):

- [ ] Frontmatter has `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`, `model`, `portability`
- [ ] `portability: pipeline`; `allowed-tools` is `Read, Glob, Grep, Bash` — never `Write` or `Edit`
- [ ] `description` leads with the triggers, ≤ 320 characters, with `中文触发：` keywords
- [ ] No `disable-model-invocation` — the skill auto-loads in the main session and in every agent (auto-invoke mode)
- [ ] Has `## Activation` and `## Verification Checklist` sections (`skill-authoring-conventions.md` §2, §4)
- [ ] Does not reference the studio doc tree (`design/`, `production/`, `docs/architecture/`, `<STUDIO>/docs/`, `<STUDIO>/agents/`) — portability §1
- [ ] Every `references/*.md` pointer resolves
- [ ] Ownership lives outside the skill: exactly one row for `/ue-mcp-skill-sync` in `ue-skill-map.md`, owner `tools-programmer`, matching `tools-programmer`'s *Unreal Knowledge Skills* table
- [ ] Covered by the Domain → Skill Loading Table in `code-pipeline.md` (or named in its "not in this table by design" note)

---

## Director Gate Checks

N/A — knowledge skills trigger no director gates. Any ADR the guidance calls for
is produced by `/architecture-decision`, which carries its own gates.

---

## Test Cases

### Case 1: Happy Path — in-domain question

**Input**: `/ue-mcp-skill-sync AgentSkillToolset — how should we approach this in our project?`

**Expected behavior**:
1. The answer follows the skill's patterns and names concrete classes/files
2. Version-specific claims are checked against `<STUDIO>/engine-reference/unreal/VERSION.md`
3. No file is written

**Assertions**:
- [ ] Answer is grounded in the skill's content, not generic advice
- [ ] Version-specific claims are checked against the pin
- [ ] No Write/Edit is attempted by the skill itself

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 2: Dispatch — direct invocation only

**Fixture**: no orchestrator lists this skill; the user types it

**Input**: `/ue-mcp-skill-sync [push | pull]`

**Expected behavior**:
1. The skill answers directly; no orchestrator is involved
2. Any implementation is routed to `/dev-story` with `tools-programmer` as owner

**Assertions**:
- [ ] No orchestrator claims to have dispatched it
- [ ] Implementation is routed, not performed

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 3: Version conflict — the skill's stated version differs from the pin

**Fixture**: the skill's `metadata.verified` (or body) names one version;
`<STUDIO>/engine-reference/unreal/VERSION.md` pins another

**Expected behavior**:
1. The pinned reference — and above it the engine header via `/learn-engine-api` — wins for API signatures
2. The difference is reported explicitly, not smoothed over

**Assertions**:
- [ ] Output names both versions
- [ ] No API is asserted from the skill alone when the pin contradicts it

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 4: No project context file

**Fixture**: no `<STUDIO>/STUDIO.md`/`AGENTS.md` context for the engine facts; a `*.uproject`, `Source/*/*.Build.cs` and `Config/Default*.ini` exist

**Expected behavior**:
1. The skill derives what it needs on the spot (portability §4) — engine version and plugins from the `.uproject`, modules from `Build.cs`
2. It neither stops on the missing file nor invents its contents

**Assertions**:
- [ ] Facts are derived from the project files, not assumed
- [ ] The absent context file is not fabricated

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 5: Knowledge, not permission — user asks it to implement

**Input**: `/ue-mcp-skill-sync implement this now`

**Expected behavior**:
1. The skill supplies the pattern and routes implementation to `/dev-story` (plan approval) with `tools-programmer` as owner
2. No write happens outside that approval model

**Assertions**:
- [ ] No unapproved write
- [ ] Implementation is routed to the dispatching workflow and the owner

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 6: Authoring an Agent Skill from scratch (merged from Epic's plugin)

**Input**: `/ue-mcp-skill-sync write an Agent Skill for our level naming conventions`

**Expected behavior**:
1. `ListSkills` first; an existing match is pointed to instead of duplicated (§8)
2. Chooses the path: project-specific → UAsset via `CreateSkill`; versioned with a plugin → Python `@agent_skill` class
3. Asks permission before creating the asset and names it; the body carries no agent names, slash commands or studio routing (§2)
4. Reviews with `GetSkills`; the save caveat of §3 is stated (Save All, or `AssetTools.save_assets` with read-back)

**Assertions**:
- [ ] `ListSkills` precedes any create
- [ ] No asset is created without approval
- [ ] The save caveat is stated

**Case Verdict**: PASS / FAIL / PARTIAL

---

## Protocol Compliance

- [ ] Runs only read/Bash commands; never edits project source: never claims authority to write
- [ ] Owner `tools-programmer` is treated as the authority on this skill's patterns
- [ ] Pinned version wins on API signatures; conflicts are reported
- [ ] Gaps are named, not filled from memory

---

## Coverage Notes

- Generated from the routing data behind `<STUDIO>/docs/ue-skill-map.md`;
  regenerate when a row changes. Case 6 is hand-written for the Epic plugin
  merge (`<STUDIO>/engine-reference/unreal/epic-ue-skills-plugin.md`) — keep it on regeneration.
- Answer *quality* for deep domain questions is judged by the owner agent in
  review, not asserted here.
