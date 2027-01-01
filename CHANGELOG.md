# Changelog

## 2.0.0 — 2026-12-31

- Upgraded upstream snapshot to `AdaSeraph/Claude-Code-Game-Studios` `main` @
  `ec31413a5fffbe2ba1cb1066751a54332b1cc03f` (Snapshot v4; zero excluded
  uncommitted edits).
- Expanded inventory to **169 skills** (+7 Snapshot v4 skills), **52 role
  agents / presets** (+3 roles, **8 delegating**), `workflow-docs/P0_TRACEABILITY_MATRIX.md`,
  `tools/anim-build/` (65 updated files + 3 new offline test suites; note: 3 of
  11 tests in `test_clean_hub_p0_gates.py` pass vacuously on Linux when Windows
  `ROUND_A_DIR` is absent, while the 8 synthetic P0 tests run real assertions),
  and `tools/unreal-plugins/AnimLoco/` (35 updated files).
- **Breaking / cleanup**: removed pure Claude host files
  (`studio/settings.json`, `studio/settings.local.json`, `studio/statusline.sh`),
  renamed `workflow-docs/CLAUDE.md` → `DOCS-CONVENTIONS.md`,
  `docs/CLAUDE-local-template.md` → `AGENTS-local-template.md`, and
  `studio-tests/CLAUDE.md` → `AGENTS.md`.
- Added reproducible converter modules `scripts/convert_hooks_and_scripts.py`,
  `scripts/convert_studio_tests.py`, and `scripts/convert_tools_and_mcp.py`, plus
  generalized `apply_overrides()` (preserving PR #1 `htmlparser2@12.0.0` /
  `domutils@4.1.2` lockfiles and PR #2 `.agents/environment.json`).
- Adapted all **19** `studio/hooks/*.sh` scripts into standalone DSH CLI
  guardrails (including `validate-animloco-mcp.sh` `--command` and port range
  `8011..8029`), adapted all **34** `studio/scripts/*` helpers, and synced
  `studio/studio-tests/catalog.yaml` to **221 specs** (0 drift).
- Added `als-agent-bridge` (`http://127.0.0.1:8012/mcp`, `disabled: true`) to
  `cordis.patch.yml` alongside `unreal-mcp` (:8000) and `animloco` (:8017);
  rewrote `studio/tools/mcp/setup-mcp.sh` and added pure-stdlib
  `lib/dsh-mcp-config.mjs` (`dsh-config --format yaml|json`) with 93 offline
  checks.
- Added structured `## DSH Runtime Constraints` to all 52 role presets, repaired
  `als-reconstruct` YAML frontmatter and `anim-blueprint-architect`'s invalid
  `ue-blueprint-specialist` `skills:` entry, updated `workflow-skill-map.md`'s
  `animloco` row, kept all 5 `studio/upstream-docs/` files verbatim, mapped
  `read_file` → `read` / `AskUserQuestion` → `ask_user_question` / `WebFetch`
  → `web_fetch`, and cleaned residual Claude-host references across skills,
  docs, engine references, agents, and tools.
- Made `scripts/build.py`, `scripts/make_index.py`, `studio-doctor`, and
  `tests/test_bundle.py` fully manifest-driven (schema 2 `studio/manifest.json`),
  added a zero-Claude-residual gate with an anti-vacuity self-test, added
  offline syntax/unit/smoke suites to `tests/test_bundle.py`, and updated CI to
  include Node.js 22 and `scripts/make_index.py --check`.

## 1.0.0 — 2026-12-15

- Initial DSH bundle port of the Unreal Edition studio from commit `39466ca`.
- 162 DSH skills, including explicit DSH preflight steps for the 68 source skills
  that had Claude Code shell preludes.
- Root **UE Studio** preset and 49 `ue-studio-<role>` role presets, with one
  shared runtime context and subagent role delegation at depth 3.
- Bundled runtime with adapted helper paths, docs, templates, engine reference,
  Unreal tooling and MCP extension sources.
- Optional disabled DSH MCP server rows for Epic's `unreal-mcp` (port 8000) and
  AnimLoco (port 8017); DSH-specific `/setup-mcp` and `/studio-doctor` skills.
- English and Chinese plugin metadata and repository README; MIT license and
  generated third-party notices.
- Structural and helper-smoke test suite.
