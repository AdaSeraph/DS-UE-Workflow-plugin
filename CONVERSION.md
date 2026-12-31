# Conversion notes (v2.0.0)

This document records how the upstream `Claude-Code-Game-Studios` repository
(`main` @ `ec31413a5fffbe2ba1cb1066751a54332b1cc03f`, Snapshot v4) is
reproducibly translated into the `@adaseraph/dsh-ue-studio` DSH `^0.3.0-rc.2`
bundle. The single authoritative inventory is generated into
`studio/manifest.json` (schema `2`).

## Summary

| Upstream asset | DSH representation (v2.0.0) |
|---|---|
| 169 skill directories (`SKILL.md` + resources) | 169 DSH skills in `studio/skills/`, loaded by `dsh-skill-filesystem` |
| 68 skills with `!` shell preludes | Explicit **DSH preflight** command blocks; not auto-run |
| 52 agent cards (8 declaring `Agent`) | Root `ue-studio` + 52 `ue-studio-<role>` presets with `## DSH Runtime Constraints` |
| `Agent` tool (`subagent_type`) | Official `subagent` tool with `agent_preset: ue-studio-<role>`, `maxDepth: 3` |
| Legacy `read_file` tool mentions | Mapped to `read` (preserving Unreal API names like `AssetTools.read_file`) |
| `.claude/settings.json`, `settings.local.json`, `statusline.sh` | **Removed** in v2.0.0 (replaced by DSH permissions & standalone CLI guardrails) |
| 19 `.claude/hooks/*.sh` scripts | 19 standalone DSH-compatible CLI guardrail scripts in `studio/hooks/` |
| 34 `.claude/scripts/*` helpers | 34 DSH-adapted scripts in `studio/scripts/` (plugin-root fallbacks removed, quoted env vars) |
| `studio-tests/` (`CLAUDE.md` + specs + `catalog.yaml`) | `studio/studio-tests/AGENTS.md` + 221 adapted specs (169 skills + 52 agents, 0 drift) |
| `docs/P0_TRACEABILITY_MATRIX.md` & root docs | `studio/workflow-docs/` (`docs/CLAUDE.md` → `DOCS-CONVENTIONS.md`, `CLAUDE-local-template.md` → `AGENTS-local-template.md`) |
| Deterministic HTTP MCP endpoints | 3 disabled `streamable-http` rows in `cordis.patch.yml`: `unreal-mcp` (:8000), `animloco` (:8017), `als-agent-bridge` (:8012) |
| Local-path stdio / custom-port MCP channels | `studio/tools/mcp/setup-mcp.sh dsh-config` + `lib/dsh-mcp-config.mjs` (YAML/JSON) |
| `LICENSE`, `CHANGELOG.md`, `UPGRADING.md`, `CONTRIBUTING.md`, `SECURITY.md` | Verbatim MIT history in `studio/upstream-docs/` (unmodified) |

## Reproducible Converter Pipeline

Running `python3 -B scripts/build.py --source <upstream-checkout>` executes all
stages deterministically from `git archive` (never from an uncommitted working
tree) and uses `tarfile` `filter="data"` when available:

1. **Core builder (`scripts/build.py`)**
   - `build_skills()` — converts all 169 skills, rewrites frontmatter to DSH
     keys, maps `AskUserQuestion` → `ask_user_question`, `WebFetch` →
     `web_fetch`, and `read_file` → `read` inside `metadata.allowed-tools` and
     skill prose/references, cleans legacy `description` triggers, converts `!`
     preludes into **DSH preflight** blocks, replaces `$ARGUMENTS`, and repairs
     unquoted YAML scalar colons (notably `studio/skills/als-reconstruct/SKILL.md`,
     recorded in `FRONTMATTER_REPAIRS`).
   - `build_agents()` — converts all 52 agent cards, fixes invalid non-skill
     entries in `skills:` (moves `ue-blueprint-specialist` out of
     `anim-blueprint-architect`'s `skills:` list into a `related_agents` note,
     recorded in `AGENT_FRONTMATTER_REPAIRS`), and emits structured
     `## DSH Runtime Constraints`.
   - `build_support_trees()` — skips pure Claude host files
     (`settings.json`, `settings.local.json`, `statusline.sh`), renames
     `workflow-docs/CLAUDE.md` → `DOCS-CONVENTIONS.md` and
     `docs/CLAUDE-local-template.md` → `AGENTS-local-template.md`, maps
     `docs/P0_TRACEABILITY_MATRIX.md` → `workflow-docs/P0_TRACEABILITY_MATRIX.md`,
     copies `.claude/hooks` & `.claude/scripts` with `shell=False` for clean
     conversion, copies `tools/` & `studio-tests/`, and copies the 5
     `studio/upstream-docs/` files **verbatim** via `shutil.copy2`.
2. **`scripts/convert_hooks_and_scripts.py`**
   - `convert_hooks()` — converts all 19 hooks to standalone DSH CLI
     guardrails (removes broken `[ -d ".claude" ]` preamble, `CLAUDE_PROJECT_DIR`,
     and plugin-root fallbacks; quotes `"$DSH_UE_STUDIO_ROOT"`; fixes
     `validate-skill-change.sh`, `session-start.sh`, `detect-gaps.sh`,
     `update-check.sh`, `yaml-helper.sh`; updates `validate-animloco-mcp.sh` to
     enforce isolated port range `8011..8029` and accept `--command "<cmd>"`).
   - `convert_scripts()` — converts all 34 scripts (quotes
     `"$DSH_UE_STUDIO_ROOT"`, removes `dirname/../..` plugin-root fallbacks,
     updates `agent-check.sh`, `compat-inventory.sh`, `skill-lint.sh`,
     `project-state.sh`, `config-set.sh`, `yaml-get.awk`,
     `migrate-v1-config.sh`, `story-status.sh`, `write-guard.sh`,
     `code-markers.sh`).
3. **`scripts/convert_studio_tests.py`**
   - Renames `studio-tests/CLAUDE.md` → `AGENTS.md` and rewrites links,
     adapts `README.md`, `quality-rubric.md`, templates, and existing specs,
     and syncs `catalog.yaml` to cover all **169 skills + 52 agents = 221
     specs** with zero drift or null entries.
4. **`scripts/convert_tools_and_mcp.py`**
   - Cleans `tools/anim-build/`, `tools/unreal-plugins/` (including `AnimLoco`
     and `VibeUE` docs while keeping `VibeUE/Source/.../Module.cpp`,
     `MakePlugin.ps1`, `AssetTools.read_file`, and `BlueprintDumpTool/` intact),
     `tools/blueprint-reader/` (without touching PR #1 lockfiles),
     `tools/anim-dump/`, `tools/als-reconstruction/` (preserving
     `ALSAgentBridge.uplugin` `CreatedBy`), `tools/migration/`,
     `tools/scenario-unreal/` (preserving Maya `.settings.json`),
     `tools/ue-ecosystem/`, `tools/ue-specifiers/` (preserving `NOTICE`), and
     `skills/ue5-mcp/references/`.
   - Idempotent (`0` files modified on a second pass).
5. **`scripts/overrides/` (applied last, arbitrary relative paths into `studio/`)**
   - `skills/studio-doctor/` — dynamic `manifest.json`-driven counts (no
     hardcoded `162`/`49`), fixed `doctor.sh`, `gen-index.sh`, `gen-wiring.sh`,
     and `deadpath-baseline.txt`.
   - `skills/setup-mcp/SKILL.md` — DSH v2.0.0 MCP setup guide.
   - `studio-tests/` — 12 new/adapted specs (Snapshot v4 skills/agents,
     `als-reconstruct`, `als-reconstruction-engineer`, `setup-mcp.md`).
   - `tools/blueprint-reader/{package.json,package-lock.json}` — PR #1 lockfile
     preservation (`htmlparser2@12.0.0`, `domutils@4.1.2`,
     `dom-serializer@3.2.0`; no `node_modules/`).
   - `tools/mcp/` — rewritten `setup-mcp.sh`, `install-studio-mcp.sh`,
     `lib/mcp-json.mjs`, pure-stdlib `lib/dsh-mcp-config.mjs`, `README.md`, and
     93-check offline `tests/test-setup-mcp.sh`.
6. **Finalization (`scripts/build.py`)**
   - `_adapt_skills_index_json()` — DSH paths and clean descriptions.
   - `_adapt_workflow_skill_map()` — updates the `animloco` MCP channel row to
     include `/als-architect`, `/als-gasp-architect`, `/gasp-architect`,
     `als-blueprint-architect`, `als-gasp-blueprint-architect`, and
     `gasp-blueprint-architect`.
   - `_adapt_core_dsh_docs()` & `_polish_m1_residuals()` — refreshes core DSH
     docs (`setup-requirements.md`, `config-resolution.md`, `hooks-reference.md`,
     `settings-local-template.md`, `AGENTS-local-template.md`,
     `rules/agent-memory.md`, `STUDIO.md`) and removes stale active Claude-host
     instructions across `skills/`, `docs/`, `engine-reference/`, `agents/`,
     and `workflow-docs/`.
   - `build_presets()`, `write_manifest()`, `write_notices()` — emits
     `presets/{ue-studio,agents}.patch.yml`, schema-2 `studio/manifest.json`
     (reading `mcpServers` dynamically from `cordis.patch.yml`), and
     `THIRD_PARTY_NOTICES.md`.

## Agents & DSH Runtime Constraints

- Root preset `ue-studio` loads `AGENTS.md` / `AGENTS.local.md` (not
  `CLAUDE.md`) and mounts `context.js`, `dsh-skill-filesystem`, and `subagent`
  (`maxDepth: 3`, all 52 role presets allowed).
- Role presets (`ue-studio-<role>`) preserve tool-package trimming (`tool-fs`,
  `tool-fs-search`, `tool-bash`/`tool-pwsh` omitted when `Bash` is disallowed,
  `tool-web` when `WebSearch`/`WebFetch` is declared, `tool-subagent` for the 8
  delegating roles only).
- Unsupported upstream `PresetDefinition` fields are **not** emitted as YAML
  keys. Instead, every role persona ends with a structured
  `## DSH Runtime Constraints` section documenting `model`, `maxTurns`,
  `memory`, `isolation`, `disallowedTools: Bash`, and per-skill `Bash(...)`
  allowlists.

## MCP Configuration & External Flag Notes

- `cordis.patch.yml` is the single source of truth for pre-declared HTTP MCP
  servers (all `disabled: true`, `streamable-http`):
  - `ue-studio-mcp-unreal` → `unreal-mcp` (`http://127.0.0.1:8000/mcp`)
  - `ue-studio-mcp-animloco` → `animloco` (`http://127.0.0.1:8017/mcp`)
  - `ue-studio-mcp-als-bridge` → `als-agent-bridge` (`http://127.0.0.1:8012/mcp`)
- Local-path stdio channels (`ue-mcp`, `anim-dump`, `unreal-mcp-proxy`) and
  custom ports are generated with:
  ```bash
  bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject
  ```
- **External `ue-mcp` CLI flag note**: `db-lyon/ue-mcp` accepts the external
  flag `--clients=claude-code` to emit a project-scoped config without touching
  global user configs. `setup-mcp.sh` invokes that external flag transiently
  only to import and clean up the entry into `$DSH_HOME/ue-studio-mcp-installer-state.json`,
  and never leaves a `.mcp.json` file behind.

## DSH `^0.3.0-rc.2` Honesty Boundary

- `index.js` intentionally registers only `DSH_UE_STUDIO_ROOT` via
  `ctx.shellEnv`. It does **not** mount unverified `tools/pre-execute` hook
  listeners because no DSH `0.3.0-rc.2` host runtime is bundled here to verify
  that listener API.
- `studio/hooks/*.sh` are therefore standalone CLI guardrail scripts invoked
  explicitly from workflows, git hooks, or CI rather than auto-fired on every
  tool call.
- `validate-animloco-mcp.sh` is a **best-effort advisory guardrail** implemented
  in POSIX `awk`, not a full Bash 5.2 parser; DSH host permissions and approvals
  remain the actual security boundary.
- `context.js` documents `read_file` → `read`, standalone CLI guardrails
  (including `validate-animloco-mcp.sh` port range `8011..8029`), the three HTTP
  MCP rows, `setup-mcp.sh dsh-config`, and the removal of `settings.json` /
  `statusline.sh`.

## Manifest-Driven Counts & Zero-Residual Gate

- `scripts/build.py`, `scripts/make_index.py`, `studio/skills/studio-doctor/`,
  and `tests/test_bundle.py` read counts dynamically from `studio/manifest.json`
  instead of hardcoding `162`/`49` or `169`/`52`.
- `tests/test_bundle.py` enforces a zero-Claude-residual gate (with an
  anti-vacuity self-test verifying synthetic residuals are caught and legitimate
  false positives are ignored):
  - Banned files/dirs absent (`studio/.claude`, `studio/.mcp.json`, `.mcp.json`,
    `studio/settings.json`, `studio/settings.local.json`,
    `studio/statusline.sh`, non-upstream `CLAUDE.md` / `CLAUDE.local.md`).
  - Structured provenance fields stripped (`SKILL.md` `metadata.source-format` /
    `source-path`, `manifest.json` `agents[].sourcePath`,
    `ALSAgentBridge.uplugin` `CreatedBy`).
  - Legal/history paths excluded verbatim (`LICENSE`, `THIRD_PARTY_NOTICES.md`,
    `studio/upstream-docs/**`, `**/LICENSE`, `**/NOTICE`).
  - Narrow, documented line-level exemptions for genuine non-residual tokens:
    HTTP `/mcp` & `ServerUrlPath=/mcp`, external GitHub URLs/slugs (e.g.
    `EpicGames/unreal-engine-skills-for-claude-code-plugin`), upstream C++/build
    files (`VibeUE/Source/.../Module.cpp`, `VibeUE/MakePlugin.ps1`),
    `EditorToolset.AssetTools` `read_file`, Maya `.settings.json`, external
    `ue-mcp --clients=claude-code` flag/transient cleanup,
    `VibeUE.GenerateAgentConfig` legacy `CLAUDE.md` warnings,
    `merge-local-extensions.sh` legacy detector, `als-reconstruction` headless
    runner `session/settings.json`, `BlueprintDumpTool/IMPROVEMENT_PLAN.md`,
    `anim-dump/mcp-extension/` origin comments, and negative test assertions in
    `test-setup-mcp.sh`.
- **Offline test disclosure**: in `studio/tools/anim-build/tests/test_clean_hub_p0_gates.py`,
  3 of 11 tests pass vacuously on Linux when Windows `ROUND_A_DIR` is absent; the
  other 8 synthetic P0 tests execute real assertions.
