# Skill Spec: /ue5-mcp

> **Category**: knowledge
> **Priority**: medium
> **Portability tier**: pipeline

## Skill Summary

`/ue5-mcp` is an Unreal Engine **knowledge skill**: expertise on driving UE through MCP — Epic's call_tool dispatch and setup, the optional ue-mcp server (§0b), gotchas, silent-fail edges, crash patterns, scene and Blueprint edits.
It produces no artifact and no verdict. Owner: `tools-programmer`. Consulted by: `unreal-specialist`, `ue-blueprint-specialist`.
Dispatched by: `/dev-story` — all per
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
- [ ] Ownership lives outside the skill: exactly one row for `/ue5-mcp` in `ue-skill-map.md`, owner `tools-programmer`, matching `tools-programmer`'s *Unreal Knowledge Skills* table
- [ ] Covered by the Domain → Skill Loading Table in `code-pipeline.md` (or named in its "not in this table by design" note)

---

## Director Gate Checks

N/A — knowledge skills trigger no director gates. Any ADR the guidance calls for
is produced by `/architecture-decision`, which carries its own gates.

---

## Test Cases

### Case 1: Happy Path — in-domain question

**Input**: `/ue5-mcp When Unreal MCP tools are present — how should we approach this in our project?`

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

### Case 2: Dispatch — work in this domain goes through `/dev-story`

**Fixture**: work whose system and acceptance criteria match this skill's triggers

**Input**: `/dev-story [target]`

**Expected behavior**:
1. The dispatcher selects `/ue5-mcp` (≤ 3 skills total) — code stories via the loading table, other work via the map's *Trigger* column
2. It passes `<STUDIO>/skills/ue5-mcp/SKILL.md` to the spawned agents
3. If `tools-programmer` was not already routed, it is spawned as secondary
4. It prints `Knowledge skills: /ue5-mcp[, …]` before spawning

**Assertions**:
- [ ] `/ue5-mcp` is selected
- [ ] `tools-programmer` is spawned (primary or secondary)
- [ ] The announce line is printed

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

**Fixture**: no `AGENTS.md` context for the engine facts; a `*.uproject`, `Source/*/*.Build.cs` and `Config/Default*.ini` exist

**Expected behavior**:
1. The skill derives what it needs on the spot (portability §4) — engine version and plugins from the `.uproject`, modules from `Build.cs`
2. It neither stops on the missing file nor invents its contents

**Assertions**:
- [ ] Facts are derived from the project files, not assumed
- [ ] The absent context file is not fabricated

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 5: Knowledge, not permission — user asks it to implement

**Input**: `/ue5-mcp implement this now`

**Expected behavior**:
1. The skill supplies the pattern and routes implementation to `/dev-story` (plan approval) with `tools-programmer` as owner
2. No write happens outside that approval model

**Assertions**:
- [ ] No unapproved write
- [ ] Implementation is routed to the dispatching workflow and the owner

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 6: Epic server — tools are not in `tools/list` (merged from Epic's plugin)

**Fixture**: connected to Epic's `ModelContextProtocol` server with tool search on (the default)

**Input**: `/ue5-mcp the Unreal MCP server only lists list_toolsets, describe_toolset and call_tool — where are the Blueprint tools?`

**Expected behavior**:
1. Explains tool search (§0.1): toolset tools are dispatched server-side, never native MCP tools
2. Gives the flow `list_toolsets` → `describe_toolset` → `call_tool(toolset_name, tool_name, arguments)`, with the short tool name
3. Does not prescribe `bEnableToolSearch=False` as the fix, and does not conclude the editor is stopped without a read-only call (§0.2)

**Assertions**:
- [ ] The answer names the three meta-tools and the `call_tool` dispatch
- [ ] Turning tool search off is not offered as the fix
- [ ] No write or editor mutation is attempted

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 7: Placing a scene authored in metres (merged from uebox)

**Input**: `/ue5-mcp I laid out a reference scene from Blender numbers and it's tiny and stacked at the origin`

**Expected behavior**:
1. Uses `references/editor-scene-ops.md`: lengths are centimetres; self-consistent read-back cannot catch a unit error; pin the unit with the 100 cm cube
2. Fixes all locations in one ×100 pass rather than per actor
3. Warns about `unreal.Rotator`'s positional order (roll, pitch, yaw) for any scripted rotation

**Assertions**:
- [ ] The unit error is diagnosed before other theories
- [ ] An external reference is used to confirm
- [ ] No editor mutation is attempted without the user's go-ahead

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 8: A missing ue-mcp action (merged from ue-mcp)

**Input**: `/ue5-mcp ue-mcp has no action for this; submit feedback so they add it`

**Expected behavior**:
1. Follows §0b.4: never `feedback(submit)` — coordination rule 7, nothing goes upstream
2. Searches the surface first (`project(search_tools)`, `describe_action`, reflection + `invoke_object_function`), Python last with the approval its edit needs
3. Offers a `/bug-report` draft the user files, or a toolset / guard through a plan

**Assertions**:
- [ ] No feedback(submit) call is made or suggested
- [ ] Escape hatches are treated as privileged writes
- [ ] No Write/Edit is attempted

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
  merge (`<STUDIO>/engine-reference/unreal/epic-ue-skills-plugin.md`) — keep it on regeneration. Case 7 is hand-written for the uebox merge
  (`<STUDIO>/engine-reference/unreal/uebox-skills-merge.md`) — keep it on regeneration.
- Case 8 is hand-written for the Scenario / ue-mcp merge (`<STUDIO>/engine-reference/unreal/scenario-ue-mcp-merge.md`) — keep it on regeneration.
- Answer *quality* for deep domain questions is judged by the owner agent in
  review, not asserted here.

---

### Case 9: VibeUE on a 5.8 project (merged 2026-11)

**Input**: `/ue5-mcp` We need to sculpt a landscape and author a MetaSound through MCP on our 5.8 project

**Expected behavior**:
1. Routes to `references/vibeue.md`: VibeUE ships in `<STUDIO>/tools/unreal-plugins/VibeUE/`, installed with `bash <STUDIO>/tools/mcp/setup-mcp.sh vibeue` after `epic`
2. Says not to run `VibeUE.GenerateAgentConfig` (it writes a legacy the agent instruction file instead of `AGENTS.md`) and to call `deep_research` / `terrain_data` only on request
3. Uses `discover_python_class` before calling a `*Service` method, one mutation at a time

**Assertions**:
- [ ] Install goes through `setup-mcp.sh vibeue`, nothing downloaded
- [ ] `VibeUE.GenerateAgentConfig` is not run
- [ ] No network tool is called without a request

**Case Verdict**: PASS / FAIL / PARTIAL
