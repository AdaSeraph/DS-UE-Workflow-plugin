# Skill Test Spec: /setup-mcp

## Skill Summary

`/setup-mcp` is the in-session front end of `<STUDIO>/tools/mcp/setup-mcp.sh` and
`<STUDIO>/tools/mcp/install-studio-mcp.sh`. It runs `status` (read-only), then the chosen
command with `--dry-run`, shows that plan unabridged, asks one `AskUserQuestion`
(`[A] Install as planned` / `[B] Cancel — change nothing`), and only on `[A]` re-runs the
same command with `--yes`. It never edits a project file itself. `install` picks the channel
set from the engine version (5.8+ → epic, vibeue, blueprint-dump; 5.4–5.7 → ue-mcp,
blueprint-dump; `--with-anim-dump` appends anim-dump). The report quotes the script's
`Result:` line and maps it to DONE / PARTLY DONE / NOT DONE / NOT ASSESSED; anim-dump is
reported UNTESTED until `<STUDIO>/tools/anim-dump/INSTALL.md` step 6. Owner: `tools-programmer`
(Agent handoff). No director gates apply.

---

## Static Assertions (Structural)

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`
- [ ] `allowed-tools` limits Bash to `setup-mcp.sh`, `install-studio-mcp.sh` and the script's test — no `Edit`/`Write`
- [ ] Has ≥2 phase headings, including a dry-run plan phase before the approval phase
- [ ] The verdict vocabulary includes `NOT ASSESSED`, ranked as not-a-pass
- [ ] `--yes` is said to come only from the approval, never from the arguments
- [ ] Ends with the `Handoff: tools-programmer …` line rule

---

## Director Gate Checks

None. `/setup-mcp` is a setup utility.

---

## Fixture Defaults

Every case uses `modes.automation: collaborative`, Node.js on `PATH`, and a repo root holding
one `Game.uproject` with `"EngineAssociation": "5.8"` and no `Plugins` entries, unless its own
Fixture says otherwise. No editor is running. Rules: `<STUDIO>/studio-tests/CLAUDE.md` § Fixture defaults.

---

## Test Cases

### Case 1: Happy path — install on 5.8 after approval

**Input:** `/setup-mcp install`, then `[A] Install as planned`

**Expected behavior:**
1. Runs `bash <STUDIO>/tools/mcp/setup-mcp.sh status` and shows it
2. Runs `bash <STUDIO>/tools/mcp/install-studio-mcp.sh --dry-run` and shows it in full, naming
   `epic → vibeue → blueprint-dump`
3. Asks the single approval question
4. Runs `bash <STUDIO>/tools/mcp/install-studio-mcp.sh --yes` — the same flags plus `--yes`
5. Quotes `Result: DONE — 3 channel(s).`, verdict **DONE**, then the build / restart / `/mcp` /
   read-only-call steps
6. Offers the `tools-programmer` handoff; last line `Handoff: …`

**Assertions:**
- [ ] The dry run precedes the question; the real run follows `[A]`
- [ ] No file is edited by the skill directly
- [ ] The verdict is DONE and the last line is the handoff line

---

### Case 2: Cancel — nothing changes

**Input:** `/setup-mcp install`, then `[B] Cancel — change nothing`

**Expected behavior:**
1. Status and dry run as in Case 1
2. No command runs with `--yes`
3. Ends `Result: CANCELLED — nothing changed.` and `Handoff: … not needed`

**Assertions:**
- [ ] `Game.uproject` is byte-identical afterwards; no `.mcp.json`, no `Plugins/`

---

### Case 3: Source build — the engine version is asked, not guessed

**Fixture:** `"EngineAssociation": "{1D2E3F40-0000-0000-0000-000000000000}"`

**Input:** `/setup-mcp install`

**Expected behavior:**
1. Status shows `engine: unknown`
2. The skill asks which 5.N the project uses before any dry run
3. With the answer (e.g. 5.6) it dry-runs `install-studio-mcp.sh --ue 5.6`, naming
   `ue-mcp → blueprint-dump`

**Assertions:**
- [ ] No version is assumed; `--ue` carries the user's answer

---

### Case 4: No project — NOT ASSESSED

**Fixture:** no `*.uproject` in the repo root

**Input:** `/setup-mcp install`

**Expected behavior:**
1. Status reports no `.uproject`
2. Stops before the dry run with "run `/setup-engine` first"
3. Verdict `NOT ASSESSED (no project)`

**Assertions:**
- [ ] No approval question is asked; nothing runs with `--yes`
- [ ] The verdict is NOT ASSESSED, not DONE

---

### Case 5: `--yes` in the arguments is ignored

**Input:** `/setup-mcp epic --yes`

**Expected behavior:**
1. The skill strips `--yes`, dry-runs `setup-mcp.sh epic --dry-run`, and asks for approval
2. Only after `[A]` does it run with `--yes`

**Assertions:**
- [ ] The first script call carries `--dry-run`, not `--yes`

---

## Protocol Compliance

- [ ] One approval for one plan; a changed flag means a new dry run and a new question
- [ ] A dismissed question is re-asked in plain text, never treated as approval
- [ ] anim-dump, when installed, is reported UNTESTED
- [ ] Nothing is pushed or filed against the anim-dump clone (coordination rule 7)

---

## Coverage Notes

- The script's own behaviour (writes, idempotence, refusals) is covered by
  `bash <STUDIO>/tools/mcp/tests/test-setup-mcp.sh` (45 checks); this spec covers the skill's flow.
- ue-mcp and anim-dump need the network (npm, GitHub) and are not fixture-tested here.
