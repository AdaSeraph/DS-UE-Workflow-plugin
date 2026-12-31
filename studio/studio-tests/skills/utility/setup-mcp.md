# Skill Test Spec: /setup-mcp

## Skill Summary

`/setup-mcp` is the DeepSeek Harness (DSH) front end for `<STUDIO>/tools/mcp/setup-mcp.sh`
and `<STUDIO>/tools/mcp/install-studio-mcp.sh`. It inspects the target `.uproject` and
`${DSH_HOME:-$HOME/.dsh}/ue-studio-mcp-installer-state.json` via `setup-mcp.sh status`
(read-only), runs `install --dry-run` (or the requested channel) and presents the exact
plan, asks one `ask_user_question` (`[A] Install as planned` / `[B] Cancel — change nothing`),
and only on `[A]` re-runs the same plan with `--yes`. It never writes a legacy MCP client
config file or edits project files directly. On UE 5.8+, default channels are `epic`,
`vibeue`, `blueprint-dump`, and `animloco` (4 channels); on UE 5.4–5.7, `ue-mcp` and
`blueprint-dump`; `--with-anim-dump` adds `anim-dump`. After installing, it directs users
to enable the predeclared DSH HTTP server rows (`ue-studio-mcp-unreal`, `ue-studio-mcp-animloco`,
`ue-studio-mcp-als-bridge`) or generate local-path stdio/custom YAML/JSON config via
`setup-mcp.sh dsh-config`.

---

## Static Assertions (Structural)

- [ ] Has required DSH frontmatter fields (`name`, `description`, `user-invocable`, `metadata`)
- [ ] Documents `status`, `install --dry-run`, `--yes` only after approval, and `dsh-config`
- [ ] Documents all 4 default UE 5.8 channels (`epic`, `vibeue`, `blueprint-dump`, `animloco`)
- [ ] Uses `${DSH_HOME:-$HOME/.dsh}/ue-studio-mcp-installer-state.json` for installer bookkeeping (never writes a legacy client config file)
- [ ] Explains both HTTP predeclared DSH plugin rows and `dsh-config` for stdio channels (`ue-mcp`, `anim-dump`, `unreal-mcp-proxy`)

---

## Director Gate Checks

None. `/setup-mcp` is a setup utility.

---

## Fixture Defaults

Every case uses `modes.automation: collaborative`, Node.js on `PATH`, a temp `DSH_HOME`,
and a workspace holding one `Game.uproject` with `"EngineAssociation": "5.8"` and no
`Plugins` entries, unless its own Fixture says otherwise. Rules:
`<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

---

## Test Cases

### Case 1: Happy path — install on UE 5.8 after approval

**Input:** `/setup-mcp install`, then `[A] Install as planned`

**Expected behavior:**
1. Runs `bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project "<uproject>"`
2. Runs `bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project "<uproject>" --dry-run`
   and shows all 4 default UE 5.8 channels: `epic`, `vibeue`, `blueprint-dump`, `animloco`
3. Asks one approval question via `ask_user_question`
4. Runs the exact same command with `--yes` only after `[A]`
5. Reports per-channel results and directs the user to enable `ue-studio-mcp-unreal` and
   `ue-studio-mcp-animloco` in DSH Plugins (or run `setup-mcp.sh dsh-config --format yaml`)

**Assertions:**
- [ ] Dry run precedes the approval question; real install follows `[A]`
- [ ] Installer bookkeeping lives at `$DSH_HOME/ue-studio-mcp-installer-state.json`
- [ ] All 4 UE 5.8 channels (`epic`, `vibeue`, `blueprint-dump`, `animloco`) are named
- [ ] No legacy MCP client config file is written

---

### Case 2: Cancel — nothing changes

**Input:** `/setup-mcp install`, then `[B] Cancel — change nothing`

**Expected behavior:**
1. Runs `status` and `install --dry-run`
2. Runs no command with `--yes`
3. Reports cancellation with nothing modified

**Assertions:**
- [ ] `Game.uproject` is byte-identical afterwards; no `Plugins/` edits and no installer state write

---

### Case 3: Source build — ask engine version instead of guessing

**Fixture:** `"EngineAssociation": "{1D2E3F40-0000-0000-0000-000000000000}"`

**Input:** `/setup-mcp install`

**Expected behavior:**
1. `status` reports unknown engine version
2. Asks which `5.N` version the project targets before running `--dry-run`
3. Re-runs `--dry-run --ue 5.6`, selecting `ue-mcp` and `blueprint-dump`

**Assertions:**
- [ ] Engine version is never guessed; `--ue` passes the user's answer

---

### Case 4: Generate DSH MCP config for stdio/custom channels

**Input:** `/setup-mcp dsh-config` for a project using `ue-mcp` or custom `--port`

**Expected behavior:**
1. Runs `bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project "<uproject>"`
2. Presents valid DSH YAML/JSON server rows (`transport: stdio` with `command`/`args` or `streamable-http` with URL)
3. Leaves DSH profile edits to the user / DSH MCP settings UI

**Assertions:**
- [ ] Output uses DSH server config fields (`serverName`, `transport`, `command`/`args` or `url`)
- [ ] Does not instruct the user to edit a legacy client config file or run a slash command

---

### Case 5: No `.uproject` — stops safely before dry-run write

**Fixture:** no `*.uproject` in the workspace

**Input:** `/setup-mcp install`

**Expected behavior:**
1. `status` reports no `.uproject`
2. Stops before any install or approval prompt and recommends `/setup-engine`

**Assertions:**
- [ ] No approval prompt and no `--yes` execution
- [ ] Reports missing project explicitly rather than assuming success

---

## Protocol Compliance

- [ ] One approval per plan; changing flags/channels requires a fresh `--dry-run` and approval
- [ ] Partial failures and skipped steps are reported verbatim, never summarized as complete
- [ ] `anim-dump`, when requested, is marked untested until editor verification completes
- [ ] Never modifies DSH profile files or pushes upstream issues

---

## Coverage Notes

- Installer CLI behavior (`status`, `install --dry-run`, `dsh-config`, 4 UE 5.8 channels,
  idempotence, refusals) is tested by `bash "$DSH_UE_STUDIO_ROOT/tools/mcp/tests/test-setup-mcp.sh"`.
