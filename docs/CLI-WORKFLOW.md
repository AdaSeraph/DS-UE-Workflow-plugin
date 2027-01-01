# UE Studio CLI Workflow & Cross-Reference Guide

<p align="center"><b>English</b> · <a href="CLI-WORKFLOW.zh-CN.md">简体中文</a> · <a href="../README.md">README</a></p>

> **Package:** `@adaseraph/dsh-ue-studio` **`v2.0.0`** · **DSH:** `^0.3.0-rc.2` · **Upstream commit:** `ec31413a5fffbe2ba1cb1066751a54332b1cc03f`
>
> Generated deterministically by `scripts/gen_cli_workflow_doc.py` from live repository files (`studio/manifest.json`, `package.json`, `cordis.patch.yml`, `studio/docs/workflow-skill-map.md`, `studio/skills/*/`, `studio/agents/*.md`, `presets/*.patch.yml`). Verify with `python3 -B scripts/gen_cli_workflow_doc.py --check`.

## Table of Contents

- [Coverage Summary](#coverage-summary)
- [1. Quick Environment Setup](#1-quick-environment-setup)
- [2. End-to-End Development Workflow CLI Steps (Phases 0–7)](#2-end-to-end-development-workflow-cli-steps-phases-07)
- [3. Exhaustive CLI → Skill / Agent / MCP / Trigger Matrix](#3-exhaustive-cli--skill--agent--mcp--trigger-matrix)
- [4. Reverse Lookup (MCP Channels, Delegating Agents, Skills → CLIs)](#4-reverse-lookup-mcp-channels-delegating-agents-skills--clis)

## Coverage Summary

| Metric | Live Count | Source |
|---|---|---|
| Bundled skills / with DSH preflight | 169 / 68 | `studio/manifest.json` |
| Role agents (presets) / delegating | 52 / 8 | `studio/manifest.json` |
| `studio-tests` specs (skills + agents) | 221 (169 + 52) | `studio/studio-tests/catalog.yaml` |
| Predeclared HTTP MCP rows | 3 | `cordis.patch.yml` |
| MCP & installer CLIs | 5 | `studio/tools/mcp/` |
| AnimLoco / `anim-build` root CLIs | 10 | `studio/tools/anim-build/*.py` |
| `anim-build` grouped files (`intake` / `build` / `recipes` / `tests`) | 12 / 89 / 2 py + 7 json / 16 | `studio/tools/anim-build/` |
| `blueprint-reader` CLIs | 7 | `studio/tools/blueprint-reader/` |
| `anim-dump` CLIs & tests | 10 + 3 | `studio/tools/anim-dump/` |
| `als-reconstruction` scripts & tests | 55 | `studio/tools/als-reconstruction/` |
| Migration / scenario / ecosystem / specifiers / unrealxu CLIs | 1 + 21 + 3 + 4 + 5 | `studio/tools/` |
| `studio-doctor` CLIs | 3 | `studio/skills/studio-doctor/*.sh` |
| Standalone CLI guardrail hooks | 19 | `studio/hooks/*.sh` |
| Helper scripts (incl. `yaml-get.awk`) | 34 | `studio/scripts/*` |
| Repository maintenance & test CLIs | 8 | `scripts/`, `tests/` |
| **Detailed Section 3 CLI rows / total incl. grouped scripts** | **133 / 307** | dynamic scan |
| Unique skills cross-referenced by CLIs | 97 | scanned across `studio/skills/*/` |
| Unique agents referenced directly / reached via workflow map | 1 / 52 | body scan vs `workflow-skill-map.md` |

- `package.json` `files` includes `"docs"`: **`yes`**.
- `blueprint-reader` PR #1 pins (no `node_modules/` bundled): `htmlparser2@12.0.0`, `domutils@4.1.2`, `dom-serializer@3.2.0`.
- **DSH runtime honesty boundary:** `index.js` only registers `DSH_UE_STUDIO_ROOT` via `ctx.shellEnv`. It does **not** mount auto-invoked runtime event listeners; every script in `studio/hooks/*.sh` runs as a **standalone CLI guardrail** (manual, git hook, CI, or explicit shell command). Pure legacy host config and status-bar files are removed in `v2.0.0`; per-agent `model`, `maxTurns`, `memory`, `isolation`, and `disallowedTools` guidance live in each role preset's `## DSH Runtime Constraints` section.

## 1. Quick Environment Setup

### Environment Variables & Precedence

| Variable | Purpose | Shell Syntax / Precedence |
|---|---|---|
| `DSH_UE_STUDIO_ROOT` | Absolute path to bundled `studio/` runtime (registered by `index.js` `ctx.shellEnv`) | Bash: `"$DSH_UE_STUDIO_ROOT/..."`; PowerShell: `"$env:DSH_UE_STUDIO_ROOT/..."` |
| `DSH_PROJECT_DIR` | Optional game project directory for standalone guardrail hooks | Precedence: `--project-root <dir>` > `DSH_PROJECT_DIR` > `$PWD` (no upward search) |
| `DSH_HOME` | DSH home holding MCP installer bookkeeping (`$DSH_HOME/ue-studio-mcp-installer-state.json`) | Defaults to `~/.dsh` |
| `CCGS_SOURCE` | Optional path to upstream checkout for `scripts/build.py` | Overridden by `--source <path>` |
| `PYTHONDONTWRITEBYTECODE` | Set to `1` (or pass `python3 -B`) to avoid writing `__pycache__` / `.pyc` inside the repo | Recommended for all offline checks |

### Required Tools & Project Files

- **Tools:** Git, DSH `^0.3.0-rc.2`, Bash (Git Bash on Windows), Python 3 + PyYAML (PR #2 `.agents/environment.json` installs `pyyaml` automatically when missing), Node.js 20+ (22 in CI), optional `jq`, and Unreal Engine 5.4–5.8 for Unreal-side tooling.
- **Project instruction & config files:**
  - `AGENTS.md` — project instructions & pinned engine reference (loaded via `@deepseek-ai/dsh-agent-instructions`).
  - `AGENTS.local.md` — personal gitignored overrides (copy from `"$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md"`).
  - `project.yaml` / `project.local.yaml` — primary studio settings resolved via `yaml-helper.sh resolve_config`.
  - `cordis.patch.yml` vs `setup-mcp.sh dsh-config` — `cordis.patch.yml` predeclares deterministic disabled HTTP MCP rows; `dsh-config` generates Cordis YAML or DSH Settings JSON for local-path stdio channels and custom ports.

```bash
# Verify local toolchain (bash / Git Bash)
git --version && bash --version && node --version && python3 --version
printf "DSH_UE_STUDIO_ROOT=%s\n" "${DSH_UE_STUDIO_ROOT:-<unset>}"
```

```powershell
# Windows PowerShell: run bundled POSIX scripts through Git Bash
bash "$env:DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

## 2. End-to-End Development Workflow CLI Steps (Phases 0–7)

### Phase 0 — Setup & Studio Health Check

Start a new session under the **UE Studio** preset (`ue-studio`), invoke `/studio-doctor`, and run read-only diagnostics:

```bash
# Verify runtime counts dynamically against manifest.json & inspect workspace gaps
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" structure
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" format
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" index
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" wiring
bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status
```

### Phase 1 — Project Init, Engine Pin & Config

Run `/start`, `/setup-engine unreal 5.8`, `/settings`, or `/adopt` in DSH. Equivalent direct CLI helpers:

```bash
# Inspect resolved config (never falls back to plugin root)
bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" --project-root "$PWD" resolve_config --keys workflow,rigor,engine_values

# Inspect project state & coherence against project.yaml / AGENTS.md
bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh" --root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/scripts/project-coherence.sh"

# Preview and apply config / stage updates
bash "$DSH_UE_STUDIO_ROOT/scripts/config-set.sh" modes.rigor standard --dry-run --root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/scripts/set-stage.sh" "Systems Design" --dry-run

# Legacy project migration (dry-run by default)
bash "$DSH_UE_STUDIO_ROOT/tools/migration/merge-local-extensions.sh" --from /path/to/old-checkout
bash "$DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh"
```

### Phase 2 — MCP Channels & `dsh-config` YAML/JSON

MCP is opt-in and off by default. `cordis.patch.yml` predeclares these disabled Streamable HTTP server rows:

| DSH Row ID | `serverName` | Transport | Endpoint URL | Default |
|---|---|---|---|---|
| `ue-studio-mcp-unreal` | `unreal-mcp` | `streamable-http` | `http://127.0.0.1:8000/mcp` | disabled (`disabled: true`) |
| `ue-studio-mcp-animloco` | `animloco` | `streamable-http` | `http://127.0.0.1:8017/mcp` | disabled (`disabled: true`) |
| `ue-studio-mcp-als-bridge` | `als-agent-bridge` | `streamable-http` | `http://127.0.0.1:8012/mcp` | disabled (`disabled: true`) |

Use `/setup-mcp` and `/ue5-mcp` (or run the CLI directly) to install Unreal plugins, track state under `$DSH_HOME/ue-studio-mcp-installer-state.json`, and emit DSH YAML/JSON for local-path stdio servers (`ue-mcp`, `anim-dump`, `unreal-mcp-proxy`) or custom ports in `8011..8029`:

```bash
# 1. Inspect project & default plan (always start with --dry-run)
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project /path/to/Game.uproject
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --dry-run --project /path/to/Game.uproject

# 2. Install approved channels (UE 5.8+: epic,vibeue,blueprint-dump,animloco; 5.4-5.7: ue-mcp,blueprint-dump)
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project /path/to/Game.uproject --channels epic,vibeue,blueprint-dump,animloco --copy

# 3. Emit DSH Cordis patch YAML or Settings JSON (stdout only, writes nothing)
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject --channels all
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format json --project /path/to/Game.uproject --channels ue-mcp,anim-dump --host-dir /path/to/unreal-mcp
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject --channels epic --proxy --engine /path/to/UE_5.8
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --channels animloco,als-agent-bridge --animloco-port 8019 --als-port 8013

# Direct Node.js stdlib backends
node "$DSH_UE_STUDIO_ROOT/tools/mcp/lib/dsh-mcp-config.mjs" --help
node "$DSH_UE_STUDIO_ROOT/tools/mcp/lib/mcp-json.mjs" uproject-status /path/to/Game.uproject ModelContextProtocol VibeUE AnimLoco
```

> **Safety note:** Local MCP endpoints have no authentication and can mutate live editor state. Prefer `--dry-run`, keep projects under Git, and avoid `VibeUE.GenerateAgentConfig` (it writes a legacy instruction filename rather than DSH's `AGENTS.md`).

### Phase 3 — Design, Architecture & Production Helper Scripts

Helpers under `studio/scripts/` emit **observations, never verdicts** (`STUDIO.md` § Context Management):

```bash
# Design & review checks (invoked by /design-review, /map-systems, /review-all-gdds, /gate-check)
bash "$DSH_UE_STUDIO_ROOT/scripts/gdd-structure-check.sh" design/gdd/combat.md
bash "$DSH_UE_STUDIO_ROOT/scripts/review-scope.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/review-receipts.sh" hash design/gdd/combat.md
bash "$DSH_UE_STUDIO_ROOT/scripts/registry.sh"

# Architecture & ADR tracking (/architecture-review, /create-epics, /create-stories, /dev-story)
bash "$DSH_UE_STUDIO_ROOT/scripts/adr-status.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/adr-dep-graph.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/artifact-check.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/inputs-check.sh"

# Stories, session state & QA/debt metrics (/sprint-status, /story-done, /asset-audit, /smoke-check)
bash "$DSH_UE_STUDIO_ROOT/scripts/story-status.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/story-facts.sh" --lint
bash "$DSH_UE_STUDIO_ROOT/scripts/session-state.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/asset-scan.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/content-count.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/code-markers.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/bug-stats.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/debt-register.sh"

# C++ UHT reflection specifier check (/ue-cpp-foundations, /ue-k2node-custom-nodes)
python3 -B "$DSH_UE_STUDIO_ROOT/tools/ue-specifiers/check_specifiers.py" Source/MyGame
```

### Phase 4 — Gameplay & AnimLoco Snapshot v4 Distillation

Isolated MCP port rule: **always use `8011..8029`** (`8017` default for AnimLoco, `8011`/`8012`/`8013` for source/target/H bridges — **never** default `8000`). Use `--dry-run` first to inspect resolved `PARAMS` and `--may-write` scopes offline.

```bash
# 1. Deploy AnimLoco plugin (--copy recommended for DSH) & build modules under compile lock
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/sync_animloco_plugin.py" --hosts /path/to/HostProject --plugins AnimLoco --copy
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/safe_ubt_build.py" --project /path/to/Game.uproject --engine /path/to/UE_5.8 --port 8017 --module AnimBuildRuntime --module AnimBuildEditor

# 2. Export clean-room raw FBX inputs (isolated ports) & import into clean hub
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source uefn --port 8011
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source als --port 8012
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-overlays --port 8013
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-ragdoll --port 8013
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" import-raw --project /path/to/CleanHub.uproject --port 8017

# 3. Intake -> distill universal recipe -> reconstruct / extend -> build-clean-hub (--force)
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" intake --project /path/to/CleanHub.uproject --port 8017 --out /path/to/intake --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" distill --arch gasp --project /path/to/CleanHub.uproject --port 8017 --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" build-clean-hub --project /path/to/CleanHub.uproject --port 8017 --target all --arch all --force --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" extend --arch als --project /path/to/CleanHub.uproject --target-root /Game/_AnimBuild/Human_ALS --spec "$DSH_UE_STUDIO_ROOT/tools/anim-build/recipes/extensions/als-slide.ext.json" --force --port 8017 --dry-run

# 4. Snapshot v4 focused verification, Gate 2/3/4 audit, final report & golden manifest
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" verify --run --mode snapshot-v4 --only Human_GASP,Human_ALS,Human_ALS-GASP --project /path/to/CleanHub.uproject --port 8017 --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" audit-clean-hub --project /path/to/CleanHub.uproject --port 8017 --require-cold-boot --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" report-final --mode snapshot-v4 --project /path/to/CleanHub.uproject --doctor-rc 0 --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" golden --port 8017 --output /path/to/v4-golden.json

# 5. Headless AnimBP/Chooser dump & structural diff (anim-dump)
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/headless/run-headless.sh" --engine /path/to/UE_5.8 --project /path/to/Game.uproject
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py" anim expected.txt actual.txt
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py" chooser expected.json actual.json
```

**Bundled recipes & capability extensions (`studio/tools/anim-build/recipes/`):**

| Recipe / Extension File | Type | Role |
|---|---|---|
| `studio/tools/anim-build/recipes/als-gasp-universal.recipe.json` | Universal recipe / spec | Zero-path-coupling, cross-species universal true-hybrid recipe combining a GASP Motion Matching + Warping + Traversal propulsion base with native UAnimLayerInterface linked overlay layers and 100% engine-native LayeredBoneBlend upper-domain isolation plus TwoBoneIK weapon grip. |
| `studio/tools/anim-build/recipes/als-universal.recipe.json` | Universal recipe / spec | Zero-path-coupling, cross-species universal semantic recipe distilled from ALS V4 state-machine, curve-driven, multi-overlay, foot-locking, and smooth-camera architecture. Includes automatic kinematic curve inversion for raw external sequences lacking pre-baked ALS curves. |
| `studio/tools/anim-build/recipes/biped_traversal_specs.json` | Universal recipe / spec | Biped traversal montage / MotionWarping specs (34 montage entries) |
| `studio/tools/anim-build/recipes/extensions/als-gasp-combat-overlay.ext.json` | Extension (`.ext.json`) | Layered combat combo and aiming overlay extension for the ALS-GASP hybrid architecture. Runs combo montages and aim transitions strictly inside the overlay domain rooted at @overlay.root using native LayeredBoneBlend, keeping the GASP Motion Matching propulsion domain and PoseHistory uncontaminated. |
| `studio/tools/anim-build/recipes/extensions/als-slide.ext.json` | Extension (`.ext.json`) | Official ALS-standard capability extension injecting a pure external Slide animation into the native Grounded state machine with bidirectional compound boolean transition ASTs and an engine-native ActorComponent (BPC_ALS_SlideAction). |
| `studio/tools/anim-build/recipes/extensions/gasp-traversal-and-slide.ext.json` | Extension (`.ext.json`) | Standard GASP extension recipe for Sprint, Slide (entry/loop/exit pose groups), and MotionWarping Traversal (Hurdle, Vault, Mantle, Climb). |
| `studio/tools/anim-build/recipes/gasp-universal.recipe.json` | Universal recipe / spec | Zero-path-coupling, cross-species universal semantic recipe distilled from GASP Motion Matching architecture. |

### Phase 5 — Standalone Guardrail Hooks

Run scripts under `"$DSH_UE_STUDIO_ROOT/hooks/"` manually, in git hooks, or in CI. They resolve workspace files via `--project-root <dir>` > `DSH_PROJECT_DIR` > `$PWD` (never falling back to the plugin directory):

```bash
# AnimLoco port-isolation guard (CLI --command mode & stdin-JSON mode; exit 0=allow, 2=block)
bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" --command "UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"
printf '{"tool_input":{"command":"UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh"

# Workspace gap check, session summary & config resolution
bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/hooks/session-start.sh" --project-root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" --project-root "$PWD" resolve_config --keys workflow,rigor

# Commit / push / write / read / asset / registry / artifact / skill guards (stdin JSON)
printf '{"tool_input":{"command":"git commit -m \"feat: example\""}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-commit.sh" --project-root "$PWD"
printf '{"tool_input":{"file_path":"design/gdd/combat.md"}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-read.sh" --project-root "$PWD"
printf '{"tool_input":{"file_path":"project.yaml"}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-write.sh" --project-root "$PWD"
```

### Phase 6 — Verification & Offline Testing

```bash
# Studio health & wiring checks (plus studio-tests/AGENTS.md + catalog.yaml)
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" all
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-wiring.sh" --check

# 3 Snapshot v4 offline AnimLoco suites (run with python3 -B to avoid __pycache__)
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_stage0_foundation.py"
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_m1_wrappers_and_cli.py"
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_clean_hub_p0_gates.py"

# Additional offline tool test suites
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/tests/test-setup-mcp.sh"
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-chooser-t3d.sh"
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-dump-diff.sh"
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-resolve-enums.sh"
python3 -B "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/tests/test_gates.py"

# Full repository verification (manifest counts, zero-residual gate, AST, bash -n, node --check, smokes, docs drift)
python3 -B tests/test_bundle.py
node tests/js_smoke.mjs
```

> **Linux baseline disclosure:** `test_clean_hub_p0_gates.py` defines 11 test methods — 8 execute real synthetic P0 assertions on Linux, while **3 of 11** pass vacuously when Windows `ROUND_A_DIR` (`D:\AnmationBP\AnimDistillCleanHub\Saved\AnimLoco\round_a`) is absent.
> **`studio-tests/` catalog:** `studio/studio-tests/AGENTS.md` + `catalog.yaml` track **221** specs (169 skills + 52 agents), verified with zero drift by `tests/test_bundle.py`.

### Phase 7 — Upstream Sync, Rebuild & Release

```bash
# Full reproducible rebuild from pinned upstream commit
python3 -B scripts/build.py --source /path/to/upstream-checkout

# Fast preset-only regeneration (byte-idempotent)
python3 -B scripts/build.py --presets-only

# Regenerate & verify these CLI workflow docs
python3 -B scripts/gen_cli_workflow_doc.py
python3 -B scripts/gen_cli_workflow_doc.py --check

# Bundle maintenance only: regenerate studio/docs/skills-index.json (writes file; NOT read-only)
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-index.sh"

# Validate / update plugin marketplace index.json
python3 -B scripts/make_index.py --check
python3 -B scripts/make_index.py --expect-commit <40-hex-release-sha>
```

> **Release commit-pinning reminder:** Always run `python3 -B scripts/make_index.py` **after** committing the package (and again on the final merged commit on `main`) so `index.json` pins the exact release SHA rather than a pre-merge commit.

## 3. Exhaustive CLI → Skill / Agent / MCP / Trigger Matrix

> **How references are classified (zero fabrication):**
> - **Referencing Skills:** skills whose files under `studio/skills/<skill>/` (`*.md`, `*.sh`, `*.py`, `*.mjs`, `*.js`) match the script's exact filename/key.
> - **Direct Agents:** role cards (`studio/agents/<role>.md`) mentioning the script in the role body *above* the auto-generated `## Studio Commands` footer. Footers are noted separately so auto-generated maintenance links (`doctor.sh wiring`, `setup-mcp.sh`) are never misreported as direct agent execution.
> - **Standalone / repo scripts** with no direct skill/agent reference show `—`.

### 3.1 MCP & Installer CLIs (`studio/tools/mcp/`)

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/tools/mcp/setup-mcp.sh` | subcmds: `status`, `dsh-config`, `epic`, `ue-mcp`, `uemcp`, `vibeue`, `blueprint-dump`, `bpdump`, `anim-dump`, `animloco`, `install`, `remove`; flags: `--project`, `--port`, `--als-port`, `--animloco-port`, `--engine`, `--version`, `--format`, `--proxy`, `--ue`, `--channels`, `--with-anim-dump`, `--copy` (+5) | `/setup-engine`, `/setup-mcp`, `/studio-doctor`, `/ue-editor-tools`, `/ue-mcp-skill-sync`, `/ue5-mcp` | — *(cited in 12 agent `## Studio Commands` MCP lines)* | `als-agent-bridge`, `anim-dump`, `animloco`, `blueprint-dump`, `ue-mcp`, `unreal-mcp`, `vibeue` | Manual CLI / `/setup-mcp`; generates DSH YAML/JSON (`dsh-config`), never writes legacy client config; called by: `hooks/detect-gaps.sh` |
| `studio/tools/mcp/install-studio-mcp.sh` | flags: `--with-anim-dump`, `--dry-run`, `--yes`, `--copy`, `--junction`, `--ue`, `--channels`, `--project`, `--animloco-port`, `--format` | `/ue5-mcp` | — | `anim-dump`, `animloco`, `blueprint-dump`, `ue-mcp`, `unreal-mcp`, `vibeue` | Wrapper forwarding to `setup-mcp.sh install` (UE 5.8+: epic, vibeue, blueprint-dump, animloco; 5.4–5.7: ue-mcp, blueprint-dump) |
| `studio/tools/mcp/lib/dsh-mcp-config.mjs` | flags: `--format`, `--project`, `--channels`, `--proxy`, `--port`, `--als-port`, `--animloco-port`, `--host-dir`, `--engine`, `--pin-file`, `--state`, `--ue-mcp-version`, `--platform`, `--arch` | — | — | `als-agent-bridge`, `anim-dump`, `animloco`, `ue-mcp`, `unreal-mcp` | Pure Node.js stdlib backend invoked by `setup-mcp.sh dsh-config`; emits YAML/JSON to stdout |
| `studio/tools/mcp/lib/mcp-json.mjs` | subcmds: `uproject-status`, `uproject-enable`, `uproject-disable`, `mcp-list`, `mcp-get`, `mcp-set`, `mcp-remove`; flag: `--dry-run` | — | — | `als-agent-bridge`, `anim-dump`, `animloco`, `ue-mcp`, `unreal-mcp` | JSON helper invoked by `setup-mcp.sh` for `.uproject` and `$DSH_HOME/ue-studio-mcp-installer-state.json` |
| `studio/tools/mcp/tests/test-setup-mcp.sh` | offline bash test suite | — | — | — | Offline bash test suite run by `tests/test_bundle.py` and CI |

### 3.2 AnimLoco / `anim-build` CLIs, Grouped Modules & Tests (`studio/tools/anim-build/`)

#### Root Entrypoints

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/tools/anim-build/animloco_cli.py` | top: `--port`; subcmds (22): `status`, `launch`, `build`, `deploy-plugin`, `editor`, `build-plugin`, `intake`, `distill`, `reconstruct`, `extend`, `export-raw`, `import-raw`, `build-clean-hub`, `bootstrap-clean-hub`, `scaffold-sandbox`, `inject-combo`, `synthesize`, `verify`, `audit-clean-hub`, `report-final`, `golden`, `manifest`; nested: `editor {start\|stop\|status}` | `/ue-animation-system`, `/ue-animation-transition-math`, `/ue5-mcp` | — | `animloco` | Primary Snapshot v4 multi-port CLI (`8011..8029`; `--dry-run` offline, live steps need UE Editor) |
| `studio/tools/anim-build/editor_port_Guard.py` | subcmds: `start`, `stop`, `status` | `/ue5-mcp` | — | `animloco` | Isolated port launch/guard helper for AnimLoco editors (`8011..8029`) |
| `studio/tools/anim-build/extract_v4_golden.py` | flags: `--output`, `-o`, `--check` | — | — | `animloco` | Extract or `--check` the v4 golden manifest (needs live editor on MCP port) |
| `studio/tools/anim-build/mcp_client.py` | module / positional args | — | — | `animloco`, `unreal-mcp` | Python HTTP MCP client library imported by `anim-build` builders/verifiers |
| `studio/tools/anim-build/run_editor.py` | flags: `--may-write`, `--params`, `--url` | — | — | `animloco` | Execute an editor-side Python script over MCP (`--port`) |
| `studio/tools/anim-build/safe_ubt_build.py` | flags: `--engine`, `--project`, `--target`, `--module`, `--modules`, `--port`, `--lock-dir`, `--host-lock`, `--dll`, `--wait-timeout`, `--poll-seconds`, `--retries`, `--retry-delay`, `--extra-arg` | `/ue-gasp-rebuild`, `/ue5-mcp` | — | `animloco` | Serialized UBT compile wrapper with global/host lock and editor-exit wait; called by: `hooks/validate-animloco-mcp.sh` |
| `studio/tools/anim-build/sync_animloco_plugin.py` | flags: `--hosts`, `--all`, `--plugins`, `--all-plugins`, `--junction`, `--copy` | `/ue5-mcp` | — | `animloco`, `blueprint-dump`, `vibeue` | Deploy `AnimLoco`/`BlueprintDumpTool`/`VibeUE` plugins (`--copy` recommended for DSH) |
| `studio/tools/anim-build/traversal_synthesizer.py` | flags: `--output`, `--port`, `--forward-axis`, `--reverse`, `--tolerance-cm`, `--pretty` | `/ue-procedural-terrain-animation` | — | — | Offline traversal geometry synthesizer invoked via `animloco_cli.py synthesize` |
| `studio/tools/anim-build/verify_w03_pie_als.py` | flags: `--url` | — | — | — | Live PIE verification helper for ALS W03 benchmark |
| `studio/tools/anim-build/verify_w03_pure_als.py` | module / positional args | — | — | — | Pure-ALS W03 verification helper (editor/MCP) |

#### `intake/` Modules

| Directory Group | Count | Scripts | Referencing Skills | Direct Agents |
|---|---|---|---|---|
| `studio/tools/anim-build/intake` | 12 | `action_rules.py`, `agreement.py`, `camera_states.py`, `classify_anims.py`, `decide.py`, `editor_side.py`, `graph_digest.py`, `graph_dump.py`, `intake.py`, `overlay_layout.py`, `profile_rig.py`, `report.py` | — | — |

#### `build/` Modules (Grouped by Architecture)

| Directory Group | Count | Scripts | Referencing Skills | Direct Agents |
|---|---|---|---|---|
| `studio/tools/anim-build/build` | 39 | `abp_controlrig_editor.py`, `als_editor.py`, `build_als.py`, `build_attack.py`, `build_character.py`, `build_chooser.py`, `build_mm.py`, `build_overlays.py`, `build_playable.py`, `build_posesearch.py`, `build_procedural.py`, `character_editor.py`, `chooser_editor.py`, `compare_capture.py`, `compare_hands.py`, `compare_picks.py`, `compare_rigs.py`, `compare_runs.py`, `crouch_turn_probe.py`, `footprint_check.py`, `held_check.py`, `jitter.py`, `judge_layering.py`, `layering.py`, `leg_twist.py`, `locomotor_editor.py`, `mm_abp_editor.py`, `montage_editor.py`, `net_test.py`, `overlay_editor.py`, `overlay_sets.py`, `pie_editor.py`, `pie_test.py`, `posesearch_editor.py`, `prepare_showcase_maps.py`, `rig_shape_editor.py`, `runtime_host_editor.py`, `verify_w01_editor.py`, `w01_pure_suite.py` | — | — |
| `studio/tools/anim-build/build/als_gasp_native` | 8 | `ab_pie_benchmark_alsgasp.py`, `audit_all_gates.py`, `introspect_gaspals.py`, `stage1_data_and_curves.py`, `stage2_interfaces_and_layers.py`, `stage3_main_abp_native.py`, `stage4_character_native.py`, `stage5_ab_map.py` | — | — |
| `studio/tools/anim-build/build/als_native` | 18 | `ab_pie_benchmark_als.py`, `audit_all_gates.py`, `inspect_slide_import.py`, `introspect_als_v4.py`, `patch_abp_conduits_and_ik.py`, `patch_camera_third_person.py`, `patch_parity_polish.py`, `patch_stage3_fixes.py`, `refresh_overlay_curves.py`, `stage0_import_slide.py`, `stage1_als_data_curves.py`, `stage2_als_abp.py`, `stage2b_als_abp_k2.py`, `stage3_als_character_and_camera.py`, `stage3b_bind_abp_to_char.py`, `stage4_extend_slide.py`, `stage5_ab_map.py`, `stage5b_setup_map.py` | — | — |
| `studio/tools/anim-build/build/clean_hub` | 14 | `ab_parity_all_frame.py`, `anim_parity_scenarios.py`, `audit_final_clean_hub.py`, `build_clean_hub_map.py`, `build_creature_matrix.py`, `build_hub_widget.py`, `build_human_matrix.py`, `clean_room_matrix_pie_gate.py`, `export_raw_als.py`, `export_raw_gaspals_overlays.py`, `export_raw_gaspals_ragdoll.py`, `export_raw_uefn.py`, `generate_final_report.py`, `import_all_raw_inputs.py` | `/ue5-mcp` | — |
| `studio/tools/anim-build/build/gasp_native` | 7 | `ab_pie_benchmark.py`, `stage1_data_posesearch.py`, `stage2_abp_native.py`, `stage2b_abp_k2.py`, `stage3_character_native.py`, `stage3b_character_k2.py`, `stage4_ab_map.py` | — | — |
| `studio/tools/anim-build/build/levels` | 3 | `add_capture_cam_editor.py`, `ref_level_editor.py`, `slope_level_editor.py` | — | — |

#### `recipes/schema.py` & JSON Specifications

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/tools/anim-build/recipes/schema.py` | module / positional args | — | — | `animloco` | Zero-path-coupling semantic slot & `@clip(...)` query validator |

#### `tests/*.py` Classification

| Category | Count | Test Scripts | Notes |
|---|---|---|---|
| Offline pure-Python unit/smoke | 6 | `test_codex_01_gasp_core.py`, `test_codex_02_gasp_parkour.py`, `test_intake.py`, `test_layering.py`, `test_m1_wrappers_and_cli.py`, `test_stage0_foundation.py` | Run directly via `python3 -B` (no Unreal Editor needed) |
| Offline + Windows baseline dep | 1 | `test_clean_hub_p0_gates.py` | 11 test methods total; 8 run real synthetic P0 assertions, 3 pass vacuously on Linux when Windows `ROUND_A_DIR` is absent |
| Requires live Unreal Editor | 9 | `_build_w04_fixture.py`, `_pie_hot_swap.py`, `test_animloco_cross_host.py`, `test_animloco_in_editor.py`, `test_codex_02_gasp_parkour_in_editor.py`, `test_codex_03_als_full.py`, `test_codex_04_linked_layers.py`, `test_codex_05_gaspals_hybrid.py`, `test_codex_06_mover_gas.py` | Imports `unreal`; run inside an active editor session |

### 3.3 Other Tool CLIs & Tests

#### `blueprint-reader` (`studio/tools/blueprint-reader/` — `node_modules/` not bundled; PR #1 `htmlparser2@12.0.0`, `domutils@4.1.2`, `dom-serializer@3.2.0`)

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/tools/blueprint-reader/scripts/install-skill.mjs` | `[codex\|dsh\|both] [--allow-system-drive]` | `/ue-uasset-forensics` | — | `blueprint-reader` | Standalone skill installer (requires local `npm ci --ignore-scripts`; `node_modules` not bundled) |
| `studio/tools/blueprint-reader/web/build.mjs` | no flags (bundles `dist/`) | — | — | — | Browser edition bundler via esbuild (requires local `npm ci --ignore-scripts`) |
| `studio/tools/blueprint-reader/scripts/read-blueprint.mjs` | `<file\|URL> [more files...] [options]` | `/ue-uasset-forensics` | — | `blueprint-reader` | Offline Blueprint graph parser & compact brief CLI (`node_modules` not bundled) |
| `studio/tools/blueprint-reader/scripts/fetch-blueprint.mjs` | module (`fetchBlueprint(input)`) | — | — | — | BlueprintUE URL fetcher module (`node_modules` not bundled) |
| `studio/tools/blueprint-reader/scripts/native-parity.mjs` | `<paired-dump.json>` | — | — | — | Compares native `dump_blueprint_graph` JSON against paired clipboard text |
| `studio/tools/blueprint-reader/scripts/serve.mjs` | local HTTP reader server | — | — | — | Local HTTP server for interactive Blueprint Reader session |
| `studio/tools/blueprint-reader/helper/build.mjs` | no flags (builds fetch helper) | — | — | — | Fetch-helper bundler via esbuild (`node_modules` not bundled) |

#### `anim-dump` (`studio/tools/anim-dump/`)

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/tools/anim-dump/dump_diff.py` | subcmds: `anim`, `chooser` | `/ue-gasp-motion-matching-data`, `/ue5-mcp` | — | `anim-dump`, `blueprint-dump` | Offline structural diff for AnimBP dumps and Chooser JSON |
| `studio/tools/anim-dump/headless/chooser_t3d_to_md.py` | `[--enums <dir>] <file.t3d>` | — | — | — | AnimBP / Chooser dump helper |
| `studio/tools/anim-dump/headless/dump_animbp_graphs.py` | module / positional args | — | — | — | AnimBP / Chooser dump helper |
| `studio/tools/anim-dump/headless/export_anim_assets.py` | module / positional args | — | — | — | AnimBP / Chooser dump helper |
| `studio/tools/anim-dump/headless/run-headless.sh` | flags: `--engine`, `--project`, `--out`, `--roots`, `--script` | `/ue-gasp-motion-matching-data` | — | `anim-dump`, `blueprint-dump` | Headless UE commandlet wrapper running `export_anim_assets.py` or `dump_animbp_graphs.py` |
| `studio/tools/anim-dump/mcp-extension/Python/anim_dump_tools.py` | module / positional args | — | — | — | AnimBP / Chooser dump helper |
| `studio/tools/anim-dump/mcp-live/mcp_distill.py` | flags: `--out`, `--url`, `--roots`, `--skip`, `--no-dump`, `--classes` | — | — | — | AnimBP / Chooser dump helper |
| `studio/tools/anim-dump/mcp-live/mcpc.py` | module / positional args | — | — | — | AnimBP / Chooser dump helper |
| `studio/tools/anim-dump/mcp-live/resolve_enums.py` | module / positional args | — | — | — | AnimBP / Chooser dump helper |
| `studio/tools/anim-dump/patch-host.mjs` | `<unreal-mcp clone> [--dry-run]` | — | — | `anim-dump` | Anchored idempotent patcher for `chongdashu/unreal-mcp` clone (called by `setup-mcp.sh anim-dump`) |
| `studio/tools/anim-dump/tests/test-chooser-t3d.sh` | offline bash test suite | — | — | — | Offline bash test suite |
| `studio/tools/anim-dump/tests/test-dump-diff.sh` | offline bash test suite | — | — | — | Offline bash test suite |
| `studio/tools/anim-dump/tests/test-resolve-enums.sh` | offline bash test suite | — | — | — | Offline bash test suite |

#### `als-reconstruction` (`studio/tools/als-reconstruction/` — grouped)

| Directory Group | Count | Scripts | Referencing Skills | Direct Agents |
|---|---|---|---|---|
| `studio/tools/als-reconstruction/scripts/acceptance` | 20 | `audit_h_session.py`, `core_protocol.py`, `core_protocol_v2.py`, `core_protocol_v3.py`, `core_protocol_v4.py`, `core_trace_first_divergence.py`, `d10_captures.py`, `d10_cooked_texels.py`, `d10_interior_texels.py`, `d10_lit_sessions.py`, `d10_mips.py`, `d10_render_effect.py`, `d12_protocol.py`, `d12_protocol_v2.py`, `d12_protocol_v3.py`, `derived_data_check.py`, `footstep_audio_identify.py`, `identity_check.py`, `prepare_h_workspace.py`, `run_h_session.py` | `/als-reconstruct` | — |
| `studio/tools/als-reconstruction/scripts/manifest` | 2 | `build_inputs_manifest.py`, `build_scope_manifest.py` | — | — |
| `studio/tools/als-reconstruction/scripts/offline` | 9 | `abp_report.py`, `alsr_paths.py`, `anim_report.py`, `bp_report.py`, `cr_report.py`, `deps_report.py`, `dump_all.py`, `skeleton_report.py`, `uasset_read.py` | — | — |
| `studio/tools/als-reconstruction/scripts/pipeline` | 22 | `acceptance_checks.py`, `backfill_build_sha.py`, `bootstrap_project.py`, `build_plan.py`, `export_reference.py`, `landscape_audit.py`, `launch_editor.py`, `mcp_client.py`, `normalize_levels.py`, `normalize_metasound.py`, `normalize_recipes.py`, `package_smoke.py`, `pipeline.py`, `rediff_exports.py`, `reference_compile.py`, `run_m1.py`, `run_resilient.py`, `runtime_tests.py`, `semantic_diff.py`, `source_guard.py`, `stop_editor.py`, `ue_text.py` | `/als-reconstruct` | `ue-studio-als-reconstruction-engineer` |
| `studio/tools/als-reconstruction/tests` | 2 | `mutation_check.py`, `test_gates.py` | `/als-reconstruct` | — |

#### `migration`, `ue-specifiers`, `ue-ecosystem`, `scenario-unreal`, `unrealxu`

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/tools/migration/merge-local-extensions.sh` | flags: `--from`, `--apply`, `--report` | — | — | — | Manual migration CLI importing local additions into DSH studio layout (dry-run default) |
| `studio/tools/ue-specifiers/check_specifiers.py` | flags: `--yaml-dir`, `--engine-root`, `--json`, `--strict`, `--uht` | `/ue-cpp-foundations`, `/ue-k2node-custom-nodes` | — | — | Offline C++ reflection specifier & `meta=(...)` checker |
| `studio/tools/ue-specifiers/extract_uht_specifiers.py` | flags: `--engine-root`, `--out` | `/ue-cpp-foundations` | — | — | Extracts bare UHT specifiers from an Unreal Engine source root |
| `studio/tools/ue-specifiers/gen_specifier_docs.py` | module / positional args | `/ue-cpp-foundations` | — | — | Regenerates `benui-specifiers/` reference docs from `yaml/` |
| `studio/tools/ue-specifiers/tests/test_check_specifiers.py` | module / positional args | — | — | — | Offline fixture test (run sandboxed by `tests/test_bundle.py`) |
| `studio/tools/ue-ecosystem/monolith_api_map.py` | `<monolith clone>` | `/ue-editor-tools` | — | — | Regenerates `ue-editor-tools` `monolith-editor-api-map/gen-*.md` from monolith clone |
| `studio/tools/ue-ecosystem/port_upstreams.py` | `<hunt-dir> <repo-root>` | — | — | — | Rebuilds mechanically ported UE ecosystem skill/tool files from scratch clones |
| `studio/tools/ue-ecosystem/subsystem_map.py` | `[--refresh-evidence <monolith clone>]` | — | — | — | Generates `engine-reference/unreal/subsystem-module-header-map.md` from CSV/evidence |
| `studio/tools/scenario-unreal/port_from_upstream.py` | `python3 -I tools/scenario-unreal/port_from_upstream.py <upstream>/skills/game-engines/unreal .` | — | — | — | Re-syncs `scenario-unreal` modules and references from upstream clone |
| `studio/tools/scenario-unreal/scenario-unreal-animation/scripts/ue_anim.py` | module / positional args | `/ue-animation-system` | — | `anim-dump`, `animloco`, `blueprint-dump`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-cinematics/scripts/cine_render_callbacks.py` | module / positional args | `/ue-sequencer-cinematics` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-cinematics/scripts/ue_cine.py` | module / positional args | `/ue-sequencer-cinematics` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_audit.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_env.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_remote.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_review.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_run.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_stat.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-gameplay/scripts/ue_gameplay.py` | module / positional args | `/ue-gameplay-framework` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-gameplay/scripts/ue_gameplay_cpp.py` | module / positional args | `/ue-gameplay-framework` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-lighting-rendering/scripts/ue_light.py` | subcmds: `exposure`, `units`, `frame`, `compare`, `still-plan`, `lint-lights`, `lint-ini`, `budget`, `albedo` | `/ue-materials-rendering` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-materials/scripts/ue_materials.py` | module / positional args | `/ue-materials-rendering` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-performance/scripts/ue_perf.py` | subcmds: `budgets`, `plan`, `diagnose`, `trace`, `schema`, `gpu`, `resolution`, `report`, `check` | `/ue-performance-optimization` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_contact_sheet_job.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_pipeline.py` | subcmds: `plan`, `diff`, `package`, `compare-launcher`, `verdict`, `parse-uat`, `automation-report`, `problems` | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_pipeline_job.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-vfx/scripts/ue_vfx.py` | module / positional args | `/ue-niagara-effects` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-world-building/scripts/ue_world.py` | subcmds: `plan-landscape`, `check-spec`, `tiles`, `heightmap`, `builds` | `/ue-world-level-streaming` | — | — | — |
| `studio/tools/scenario-unreal/tests/test_family_imports.py` | module / positional args | — | — | — | Offline layout & import test (run sandboxed by `tests/test_bundle.py`) |
| `studio/tools/unrealxu/scripts/validate_engine_anchors.py` | flags: `--engine-root` | `/ue-gameplay-framework`, `/ue-k2node-custom-nodes`, `/ue-lyra-interaction`, `/ue-module-build-system`, `/ue-performance-optimization`, `/ue-procedural-generation`, `/ue-save-game-system`, `/ue-testing-debugging`, `/ue-ui-umg-slate` | — | — | Validates UE API anchors referenced in skill docs against an engine source root |
| `studio/tools/unrealxu/scripts/validate_skills.py` | module / positional args | — | — | — | Offline validator for `unrealxu` skill references |
| `studio/tools/unrealxu/ue5-architecture/scripts/generate_module_index_v2.py` | flags: `--engine-source`, `--out-dir`, `--engine-version` | `/ue-module-build-system` | — | — | Generates UE module index JSON/Markdown from engine source tree |
| `studio/tools/unrealxu/ue5-debug-validation/scripts/quick_asset_check.py` | flags: `--root`, `--asset` | — | — | — | Quick asset check helper under `unrealxu/ue5-debug-validation` |
| `studio/tools/unrealxu/ue5-debug-validation/scripts/scan_output_log.py` | flags: `--log`, `--top` | — | — | — | Summarizes errors/warnings from an Unreal Output Log file |

### 3.4 `studio-doctor` CLIs (`studio/skills/studio-doctor/`)

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/skills/studio-doctor/doctor.sh` | subcmds: `all`, `structure`, `conventions`, `deadpaths`, `format`, `engine`, `hooks`, `index`, `routing`, `wiring`, `autoinvoke`, `lyra` | `/studio-doctor` | — *(cited in 52 agent `## Studio Commands` footers for `wiring`)* | `anim-dump`, `animloco`, `epic`, `ue-mcp` | Manual / CI health check (`structure`, `format`, `index`, `wiring`, etc.) |
| `studio/skills/studio-doctor/gen-index.sh` | no flags (reads cwd / args) | `/studio-doctor`, `/ue-mcp-skill-sync` | — | — | Regenerates `studio/docs/skills-index.json` (requires Node.js) |
| `studio/skills/studio-doctor/gen-wiring.sh` | flags: `--check` | `/studio-doctor` | — | — | Syncs or `--check`s `workflow-skill-map.md` and agent `## Studio Commands` |

### 3.5 Standalone Guardrail Hooks (`studio/hooks/*.sh` — 19 total)

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/hooks/detect-gaps.sh` | flags: `--project-root` | `/studio-doctor`, `/ue5-mcp` | — | `anim-dump`, `animloco`, `blueprint-dump`, `blueprint-reader`, `epic`, `ue-mcp`, `vibeue` | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/log-agent-stop.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/log-agent.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/log-instructions.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/notify.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/pre-compact.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/session-start.sh` | flags: `--project-root` | `/settings` | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`); called by: `scripts/session-state.sh` |
| `studio/hooks/session-stop.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/update-check.sh` | flags: `--project-root`, `--check` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`); called by: `hooks/session-start.sh`, `scripts/set-stage.sh` |
| `studio/hooks/validate-agent-artifact.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/validate-animloco-mcp.sh` | flags: `--command` | `/studio-doctor` | — | `animloco` | Standalone DSH CLI guardrail (not auto-registered by `index.js`); called by: `hooks/detect-gaps.sh` |
| `studio/hooks/validate-assets.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/validate-commit.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/validate-push.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/validate-read.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/validate-registry.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/validate-skill-change.sh` | flags: `--project-root` | `/skill-hunt` | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/validate-write.sh` | flags: `--project-root` | — | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`) |
| `studio/hooks/yaml-helper.sh` | subcmds: `resolve_config`; flags: `--project-root`, `--local` | **69 skills** (see [full list](#yaml-helper-skills) below) | — | — | Standalone DSH CLI guardrail (not auto-registered by `index.js`); called by: `hooks/detect-gaps.sh`, `hooks/log-agent-stop.sh`, `hooks/log-agent.sh`, `hooks/pre-compact.sh`, `hooks/session-start.sh` (+9) |

<a id="yaml-helper-skills"></a>
**Full `yaml-helper.sh` referencing skills list (69 skills):**

`/adopt`, `/architecture-decision`, `/architecture-review`, `/art-bible`, `/asset-spec`, `/balance-check`, `/brainstorm`, `/bug-report`, `/bug-triage`, `/changelog`, `/code-review`, `/consistency-check`, `/content-audit`, `/create-architecture`, `/create-control-manifest`, `/create-epics`, `/create-stories`, `/design-review`, `/design-system`, `/dev-story`, `/gate-check`, `/help`, `/launch-checklist`, `/localize`, `/lyra-bootstrap`, `/map-systems`, `/milestone-review`, `/onboard`, `/patch-notes`, `/perf-profile`, `/playtest-report`, `/project-stage-detect`, `/propagate-design-change`, `/prototype`, `/qa-plan`, `/quick-design`, `/regression-suite`, `/release-checklist`, `/retrospective`, `/reverse-document`, `/review-all-gdds`, `/security-audit`, `/settings`, `/setup-engine`, `/skill-improve`, `/skill-test`, `/smoke-check`, `/soak-test`, `/sprint-plan`, `/sprint-status`, `/story-done`, `/story-readiness`, `/team-audio`, `/team-combat`, `/team-level`, `/team-live-ops`, `/team-narrative`, `/team-polish`, `/team-qa`, `/team-release`, `/team-ui`, `/tech-debt`, `/test-evidence-review`, `/test-flakiness`, `/test-helpers`, `/test-setup`, `/ux-design`, `/ux-review`, `/vertical-slice`

### 3.6 Helper Scripts (`studio/scripts/*` — 34 total)

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `studio/scripts/adr-dep-graph.sh` | no flags (reads cwd / args) | `/architecture-review`, `/gate-check` | `ue-studio` (`STUDIO.md`) | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/adr-status.sh` | flags: `--root` | `/create-control-manifest`, `/create-epics`, `/create-stories`, `/dev-story`, `/propagate-design-change`, `/story-done`, `/story-readiness` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/agent-check.sh` | flags: `--agent`, `--skill` | `/skill-test` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/artifact-check.sh` | flags: `--phase`, `--path` | `/gate-check`, `/help`, `/project-stage-detect` | `ue-studio` (`STUDIO.md`) | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/asset-scan.sh` | flags: `--root`, `--engine`, `--category`, `--budget`, `--max-dim`, `--sample-rates`, `--name-regex`, `--files` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/bug-stats.sh` | flags: `--today`, `--root` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `hooks/session-start.sh` |
| `studio/scripts/code-markers.sh` | flags: `--root`, `--long`, `--exclude` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/compat-inventory.sh` | flags: `--skill`, `--agent` | `/skill-test` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/config-set.sh` | flags: `--local`, `--dry-run`, `--root` | `/settings`, `/start` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/content-count.sh` | flags: `--root`, `--engine`, `--files` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/debt-register.sh` | flags: `--root`, `--register`, `--today`, `--since`, `--until`, `--older-than`, `--file`, `--category` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/flaky-stats.sh` | flags: `--root`, `--format`, `--runs`, `--all` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/gdd-structure-check.sh` | no flags (reads cwd / args) | `/adopt`, `/create-epics`, `/design-review`, `/gate-check`, `/map-systems` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/hook-input.sh` | flags: `--root`, `--new` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `hooks/validate-read.sh`, `hooks/validate-registry.sh`, `hooks/validate-write.sh` |
| `studio/scripts/inputs-check.sh` | flags: `--root`, `--from` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/md-section.sh` | flags: `--body`, `--after` | `/create-control-manifest`, `/create-epics`, `/create-stories`, `/dev-story`, `/propagate-design-change`, `/story-done` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/migrate-v1-config.sh` | flags: `--dry-run`, `--finalize` | `/adopt` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `hooks/detect-gaps.sh` |
| `studio/scripts/plan-math.sh` | flags: `--root`, `--today`, `--places` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/project-coherence.sh` | no flags (reads cwd / args) | `/setup-engine`, `/smoke-check` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/project-state.sh` | flags: `--stage`, `--root` | `/start`, `/studio-doctor` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `scripts/asset-scan.sh`, `scripts/code-markers.sh`, `scripts/content-count.sh`, `scripts/set-stage.sh` |
| `studio/scripts/read-guard.sh` | flags: `--root`, `--bounded` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `hooks/validate-read.sh` |
| `studio/scripts/registry.sh` | subcmds: `entities`, `tr`, `architecture`; flags: `--root`, `--system` | `/architecture-decision`, `/architecture-review`, `/consistency-check`, `/create-architecture`, `/design-system` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `hooks/validate-registry.sh`, `scripts/content-count.sh`, `scripts/debt-register.sh` |
| `studio/scripts/review-receipts.sh` | subcmds: `hash`, `check`, `sections-hash`, `sections-check` | `/architecture-review`, `/design-review`, `/dev-story`, `/story-done`, `/test-evidence-review` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/review-scope.sh` | flags: `--porcelain` | `/map-systems`, `/review-all-gdds` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/rotate-session-state.sh` | flags: `--dry-run` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `hooks/session-start.sh` |
| `studio/scripts/session-state.sh` | flags: `--root` | `/dev-story`, `/story-done` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/set-stage.sh` | flags: `--dry-run`, `--root` | `/gate-check`, `/start` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `scripts/config-set.sh` |
| `studio/scripts/skill-lint.sh` | flags: `--root` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/story-facts.sh` | flags: `--all`, `--sprint`, `--lint`, `--root`, `--granularity` | `/dev-story`, `/story-done`, `/story-readiness` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/story-status.sh` | no flags (reads cwd / args) | `/help`, `/sprint-status`, `/story-done` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/test-run.sh` | flags: `--dry-run`, `--no-build`, `--cmd`, `--exe`, `--platform`, `--timeout`, `--os`, `--filter`, `--log`, `--root`, `--tool` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`) |
| `studio/scripts/test-scaffold.sh` | subcmds: `godot`, `unity`, `unreal`; flags: `--dry-run`, `--list`, `--root`, `--module`, `--project`, `--date` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `scripts/write-guard.sh` |
| `studio/scripts/write-guard.sh` | flags: `--root`, `--tool`, `--agent`, `--existed`, `--abort`, `--quit` | `/create-epics` | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `hooks/validate-agent-artifact.sh`, `hooks/validate-push.sh`, `hooks/validate-write.sh` |
| `studio/scripts/yaml-get.awk` | `YG_PATH=<key> awk -f ... <file>` | — | — | — | Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`); called by: `scripts/asset-scan.sh`, `scripts/config-set.sh`, `scripts/content-count.sh`, `scripts/project-state.sh`, `scripts/read-guard.sh` (+3) |

### 3.7 Repository Maintenance & Test CLIs (8 total)

| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |
|---|---|---|---|---|---|
| `scripts/build.py` | flags: `--source`, `--commit`, `--force-snapshot`, `--keep-snapshot`, `--presets-only` | — | — | — | Reproducible upstream-to-DSH bundle builder (`--source` or `CCGS_SOURCE`) |
| `scripts/make_index.py` | flags: `--check`, `--expect-commit` | — | — | — | Generate or `--check` plugin marketplace `index.json` pinned to exact commit SHA |
| `scripts/gen_cli_workflow_doc.py` | flags: `--check` | — | — | — | Deterministic generator & `--check` drift detector for `docs/CLI-WORKFLOW*.md` |
| `scripts/convert_hooks_and_scripts.py` | library module (`build.py`) | — | — | — | Converter module invoked by `scripts/build.py` (standalone hooks & scripts) |
| `scripts/convert_studio_tests.py` | library module (`build.py`) | — | — | — | Converter module invoked by `scripts/build.py` (`studio-tests/` & `catalog.yaml`) |
| `scripts/convert_tools_and_mcp.py` | `<studio_root> [snapshot_root]` | — | — | — | Converter module invoked by `scripts/build.py` (also runnable standalone: `<studio_root> [snapshot_root]`) |
| `tests/test_bundle.py` | no flags (read-only suite) | `/studio-doctor` | — | — | Primary offline structural, zero-residual, AST/`bash -n`/`node --check`, hook/MCP/tool test suite |
| `tests/js_smoke.mjs` | no flags (Node ESM smoke) | — | — | — | Node.js ESM smoke test for `index.js` and `context.js` (invoked by `tests/test_bundle.py`) |

### 3.8 Skill-Local Helper Scripts & Embedded Plugin Python

- **Skill-local helper scripts (4):** `studio/skills/lyra-bootstrap/lyra-source.sh`, `studio/skills/lyra-bootstrap/render-template.sh`, `studio/skills/ue-gasp-asset-migration/scripts/unreal_gasp_audit.py`, `studio/skills/ue-gasp-asset-migration/scripts/unreal_gasp_validate.py`
- **Embedded skill-plugin Python (3):** `studio/skills/ue-gasp-asset-migration/assets/GASPAgentBridge/Content/Python/gasp_agent_bridge/__init__.py`, `studio/skills/ue-gasp-asset-migration/assets/GASPAgentBridge/Content/Python/gasp_agent_bridge/toolsets.py`, `studio/skills/ue-gasp-asset-migration/assets/GASPAgentBridge/Content/Python/init_unreal.py`

## 4. Reverse Lookup (MCP Channels, Delegating Agents, Skills → CLIs)

### 4.1 MCP Channels → Setup CLI, Operating Agents & Matching Skills

| Channel | Setup (`workflow-skill-map.md`) | Operating Agents | Count | Matching Skills |
|---|---|---|---|---|
| `als-agent-bridge` | `$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/procedures/README.md` (bootstrap) | `ue-studio-als-reconstruction-engineer` | 2 | `/als-reconstruct`, `/setup-mcp` |
| `anim-dump` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh anim-dump` (after `blueprint-dump`; clones chongdashu/unreal-mcp at its pin and patches it — `$DSH_UE_STUDIO_ROOT/tools/anim-dump/INSTALL.md`; opt-in, read-only, UNTESTED until its step 6) | `ue-studio-tools-programmer`, `ue-studio-ue-animation-specialist`, `ue-studio-ue-blueprint-specialist` | 5 | `/setup-mcp`, `/studio-doctor`, `/ue-animation-system`, `/ue-gasp-motion-matching-data`, `/ue5-mcp` |
| `animloco` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh animloco --project <UPROJECT> --port <port> (copy or junction)` | `ue-studio-als-blueprint-architect`, `ue-studio-als-gasp-blueprint-architect`, `ue-studio-anim-blueprint-architect`, `ue-studio-gasp-blueprint-architect`, `ue-studio-ue-animation-specialist`, `ue-studio-ue-blueprint-specialist` | 14 | `/als-architect`, `/als-gasp-architect`, `/anim-architect`, `/gasp-architect`, `/setup-mcp`, `/studio-doctor`, `/ue-als-blueprint-architecture`, `/ue-animation-system`, `/ue-animation-transition-math`, `/ue-gasp-animgraph-warping`, `/ue-gasp-data-contracts`, `/ue-gasp-motion-matching-data`, `/ue-gasp-rebuild`, `/ue5-mcp` |
| `blueprint-dump` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh blueprint-dump` (copies `$DSH_UE_STUDIO_ROOT/tools/unreal-plugins/BlueprintDumpTool`; console commands, reached by hand, by Epic's Python or by `anim-dump`) | `ue-studio-tools-programmer`, `ue-studio-ue-animation-specialist`, `ue-studio-ue-blueprint-specialist` | 3 | `/setup-mcp`, `/ue-animation-system`, `/ue5-mcp` |
| `blueprint-reader` | nothing to set up — offline, `$DSH_UE_STUDIO_ROOT/tools/blueprint-reader/` | `ue-studio-tools-programmer`, `ue-studio-ue-blueprint-specialist` | 2 | `/ue-uasset-forensics`, `/ue5-mcp` |
| `epic` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh epic` | `ue-studio-tools-programmer`, `ue-studio-ue-asset-pipeline-specialist`, `ue-studio-ue-blueprint-specialist`, `ue-studio-unreal-specialist` | 20 | `/setup-mcp`, `/studio-doctor`, `/ue-editor-tools`, `/ue-gameplay-framework`, `/ue-gasp-asset-migration`, `/ue-gasp-rebuild`, `/ue-k2node-custom-nodes`, `/ue-lyra-interaction`, `/ue-materials-rendering`, `/ue-mcp-skill-sync`, `/ue-module-build-system`, `/ue-niagara-effects`, `/ue-performance-optimization`, `/ue-procedural-generation`, `/ue-save-game-system`, `/ue-sequencer-cinematics`, `/ue-testing-debugging`, `/ue-toolset-authoring`, `/ue-ui-umg-slate`, `/ue5-mcp` |
| `ue-mcp` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh ue-mcp` | `ue-studio-technical-artist`, `ue-studio-tools-programmer`, `ue-studio-ue-animation-specialist`, `ue-studio-ue-asset-pipeline-specialist`, `ue-studio-ue-blueprint-specialist`, `ue-studio-ue-niagara-specialist`, `ue-studio-unreal-specialist` | 8 | `/setup-engine`, `/setup-mcp`, `/studio-doctor`, `/ue-animation-system`, `/ue-editor-tools`, `/ue-niagara-effects`, `/ue-testing-debugging`, `/ue5-mcp` |
| `vibeue` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh vibeue` (after `epic`) | `ue-studio-tools-programmer`, `ue-studio-unreal-specialist` | 2 | `/setup-mcp`, `/ue5-mcp` |

### 4.2 Delegating Role Agents (`ue-studio-<role>`, 8 total) → Owned Skills & CLIs

| Role Preset ID | Source Role | Owned Skills (`workflow-skill-map.md`) | Operated MCP Channels | CLIs Referenced by Owned Skills |
|---|---|---|---|---|
| `ue-studio-als-blueprint-architect` | `als-blueprint-architect` | `/als-architect` | `animloco` | — |
| `ue-studio-als-gasp-blueprint-architect` | `als-gasp-blueprint-architect` | `/als-gasp-architect` | `animloco` | — |
| `ue-studio-anim-blueprint-architect` | `anim-blueprint-architect` | `/anim-architect` | `animloco` | — |
| `ue-studio-gasp-blueprint-architect` | `gasp-blueprint-architect` | `/gasp-architect` | `animloco` | — |
| `ue-studio-lead-programmer` | `lead-programmer` | `/code-review`, `/dev-story`, `/hotfix`, `/lyra-bootstrap`, `/reverse-document`, `/story-done`, `/tech-debt` | — | `scripts/adr-status.sh`, `scripts/md-section.sh`, `scripts/review-receipts.sh`, `scripts/session-state.sh`, `scripts/story-facts.sh`, `scripts/story-status.sh` |
| `ue-studio-technical-artist` | `technical-artist` | `/asset-audit` | `ue-mcp` | — |
| `ue-studio-technical-director` | `technical-director` | `/architecture-decision`, `/architecture-review`, `/create-architecture`, `/create-control-manifest`, `/map-systems`, `/propagate-design-change` | — | `scripts/adr-dep-graph.sh`, `scripts/adr-status.sh`, `scripts/gdd-structure-check.sh`, `scripts/md-section.sh`, `scripts/registry.sh`, `scripts/review-receipts.sh`, `scripts/review-scope.sh` |
| `ue-studio-unreal-specialist` | `unreal-specialist` | `/learn-engine-api`, `/setup-engine` | `epic`, `ue-mcp`, `vibeue` | `scripts/project-coherence.sh`, `tools/mcp/setup-mcp.sh` |

### 4.3 Key Workflow & Pipeline Skills → Primary CLIs

| Skill | Owner Agent | MCP Channel(s) | Referenced CLIs / Scripts | Uses `yaml-helper.sh` preflight |
|---|---|---|---|---|
| `/adopt` | `ue-studio-producer` | — | `scripts/gdd-structure-check.sh`, `scripts/migrate-v1-config.sh` | yes |
| `/als-reconstruct` | `ue-studio-als-reconstruction-engineer` | `als-agent-bridge` | `tools/als-reconstruction/scripts/acceptance/core_protocol.py`, `tools/als-reconstruction/scripts/acceptance/core_protocol_v2.py`, `tools/als-reconstruction/scripts/acceptance/core_protocol_v4.py`, `tools/als-reconstruction/scripts/acceptance/core_trace_first_divergence.py`, `tools/als-reconstruction/scripts/acceptance/d10_captures.py`, `tools/als-reconstruction/scripts/acceptance/d10_cooked_texels.py`, `tools/als-reconstruction/scripts/acceptance/d10_interior_texels.py`, `tools/als-reconstruction/scripts/acceptance/d10_lit_sessions.py`, `tools/als-reconstruction/scripts/acceptance/d12_protocol.py`, `tools/als-reconstruction/scripts/acceptance/d12_protocol_v2.py` (+22) | — |
| `/architecture-decision` | `ue-studio-technical-director` | — | `scripts/registry.sh` | yes |
| `/architecture-review` | `ue-studio-technical-director` | — | `scripts/adr-dep-graph.sh`, `scripts/registry.sh`, `scripts/review-receipts.sh` | yes |
| `/consistency-check` | `ue-studio-game-designer` | — | `scripts/registry.sh` | yes |
| `/create-architecture` | `ue-studio-technical-director` | — | `scripts/registry.sh` | yes |
| `/create-control-manifest` | `ue-studio-technical-director` | — | `scripts/adr-status.sh`, `scripts/md-section.sh` | yes |
| `/create-epics` | `ue-studio-producer` | — | `scripts/adr-status.sh`, `scripts/gdd-structure-check.sh`, `scripts/md-section.sh`, `scripts/write-guard.sh` | yes |
| `/create-stories` | `ue-studio-qa-lead` | — | `scripts/adr-status.sh`, `scripts/md-section.sh` | yes |
| `/design-review` | `ue-studio-game-designer` | — | `scripts/gdd-structure-check.sh`, `scripts/review-receipts.sh` | yes |
| `/design-system` | `ue-studio-game-designer` | — | `scripts/registry.sh` | yes |
| `/dev-story` | `ue-studio-lead-programmer` | — | `scripts/adr-status.sh`, `scripts/md-section.sh`, `scripts/review-receipts.sh`, `scripts/session-state.sh`, `scripts/story-facts.sh` | yes |
| `/gate-check` | `ue-studio-producer` | — | `scripts/adr-dep-graph.sh`, `scripts/artifact-check.sh`, `scripts/gdd-structure-check.sh`, `scripts/set-stage.sh` | yes |
| `/help` | `ue-studio-producer` | — | `scripts/artifact-check.sh`, `scripts/story-status.sh` | yes |
| `/map-systems` | `ue-studio-technical-director` | — | `scripts/gdd-structure-check.sh`, `scripts/review-scope.sh` | yes |
| `/project-stage-detect` | `ue-studio-producer` | — | `scripts/artifact-check.sh` | yes |
| `/propagate-design-change` | `ue-studio-technical-director` | — | `scripts/adr-status.sh`, `scripts/md-section.sh` | yes |
| `/review-all-gdds` | `ue-studio-game-designer` | — | `scripts/review-scope.sh` | yes |
| `/settings` | `ue-studio-devops-engineer` | — | `hooks/session-start.sh`, `scripts/config-set.sh` | yes |
| `/setup-engine` | `ue-studio-unreal-specialist` | `ue-mcp` | `scripts/project-coherence.sh`, `tools/mcp/setup-mcp.sh` | yes |
| `/setup-mcp` | `ue-studio-tools-programmer` | `als-agent-bridge`, `anim-dump`, `animloco`, `blueprint-dump`, `epic`, `ue-mcp`, `vibeue` | `tools/mcp/setup-mcp.sh` | — |
| `/skill-hunt` | `ue-studio-tools-programmer` | — | `hooks/validate-skill-change.sh` | — |
| `/skill-test` | `ue-studio-tools-programmer` | — | `scripts/agent-check.sh`, `scripts/compat-inventory.sh` | yes |
| `/smoke-check` | `ue-studio-qa-lead` | — | `scripts/project-coherence.sh` | yes |
| `/sprint-status` | `ue-studio-producer` | — | `scripts/story-status.sh` | yes |
| `/start` | `ue-studio-producer` | — | `scripts/config-set.sh`, `scripts/project-state.sh`, `scripts/set-stage.sh` | — |
| `/story-done` | `ue-studio-lead-programmer` | — | `scripts/adr-status.sh`, `scripts/md-section.sh`, `scripts/review-receipts.sh`, `scripts/session-state.sh`, `scripts/story-facts.sh`, `scripts/story-status.sh` | yes |
| `/story-readiness` | `ue-studio-qa-lead` | — | `scripts/adr-status.sh`, `scripts/story-facts.sh` | yes |
| `/studio-doctor` | `ue-studio-tools-programmer` | `anim-dump`, `animloco`, `epic`, `ue-mcp` | `hooks/detect-gaps.sh`, `hooks/validate-animloco-mcp.sh`, `scripts/project-state.sh`, `skills/studio-doctor/doctor.sh`, `skills/studio-doctor/gen-index.sh`, `skills/studio-doctor/gen-wiring.sh`, `tests/test_bundle.py`, `tools/mcp/setup-mcp.sh` | — |
| `/test-evidence-review` | `ue-studio-qa-lead` | — | `scripts/review-receipts.sh` | yes |
| `/ue-animation-system` | *knowledge/pipeline* | `anim-dump`, `animloco`, `blueprint-dump`, `ue-mcp` | `tools/anim-build/animloco_cli.py`, `tools/scenario-unreal/scenario-unreal-animation/scripts/ue_anim.py` | — |
| `/ue-animation-transition-math` | *knowledge/pipeline* | `animloco` | `tools/anim-build/animloco_cli.py` | — |
| `/ue-cpp-foundations` | *knowledge/pipeline* | — | `tools/ue-specifiers/check_specifiers.py`, `tools/ue-specifiers/extract_uht_specifiers.py`, `tools/ue-specifiers/gen_specifier_docs.py` | — |
| `/ue-editor-tools` | *knowledge/pipeline* | `epic`, `ue-mcp` | `tools/mcp/setup-mcp.sh`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_audit.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_env.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_remote.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_review.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_run.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_stat.py`, `tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_contact_sheet_job.py`, `tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_pipeline.py`, `tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_pipeline_job.py` (+1) | — |
| `/ue-gameplay-framework` | *knowledge/pipeline* | `epic` | `tools/scenario-unreal/scenario-unreal-gameplay/scripts/ue_gameplay.py`, `tools/scenario-unreal/scenario-unreal-gameplay/scripts/ue_gameplay_cpp.py`, `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-gasp-motion-matching-data` | *knowledge/pipeline* | `anim-dump`, `animloco` | `tools/anim-dump/dump_diff.py`, `tools/anim-dump/headless/run-headless.sh` | — |
| `/ue-gasp-rebuild` | *knowledge/pipeline* | `animloco`, `epic` | `tools/anim-build/safe_ubt_build.py` | — |
| `/ue-k2node-custom-nodes` | *knowledge/pipeline* | `epic` | `tools/ue-specifiers/check_specifiers.py`, `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-lyra-interaction` | *knowledge/pipeline* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-materials-rendering` | *knowledge/pipeline* | `epic` | `tools/scenario-unreal/scenario-unreal-lighting-rendering/scripts/ue_light.py`, `tools/scenario-unreal/scenario-unreal-materials/scripts/ue_materials.py` | — |
| `/ue-mcp-skill-sync` | *knowledge/pipeline* | `epic` | `skills/studio-doctor/gen-index.sh`, `tools/mcp/setup-mcp.sh` | — |
| `/ue-module-build-system` | *knowledge/pipeline* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py`, `tools/unrealxu/ue5-architecture/scripts/generate_module_index_v2.py` | — |
| `/ue-niagara-effects` | *knowledge/pipeline* | `epic`, `ue-mcp` | `tools/scenario-unreal/scenario-unreal-vfx/scripts/ue_vfx.py` | — |
| `/ue-performance-optimization` | *knowledge/pipeline* | `epic` | `tools/scenario-unreal/scenario-unreal-performance/scripts/ue_perf.py`, `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-procedural-generation` | *knowledge/pipeline* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-procedural-terrain-animation` | *knowledge/pipeline* | — | `tools/anim-build/traversal_synthesizer.py` | — |
| `/ue-save-game-system` | *knowledge/pipeline* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-sequencer-cinematics` | *knowledge/pipeline* | `epic` | `tools/scenario-unreal/scenario-unreal-cinematics/scripts/cine_render_callbacks.py`, `tools/scenario-unreal/scenario-unreal-cinematics/scripts/ue_cine.py` | — |
| `/ue-testing-debugging` | *knowledge/pipeline* | `epic`, `ue-mcp` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-uasset-forensics` | *knowledge/pipeline* | `blueprint-reader` | `tools/blueprint-reader/scripts/install-skill.mjs`, `tools/blueprint-reader/scripts/read-blueprint.mjs` | — |
| `/ue-ui-umg-slate` | *knowledge/pipeline* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-world-level-streaming` | *knowledge/pipeline* | — | `tools/scenario-unreal/scenario-unreal-world-building/scripts/ue_world.py` | — |
| `/ue5-mcp` | *knowledge/pipeline* | `anim-dump`, `animloco`, `blueprint-dump`, `blueprint-reader`, `epic`, `ue-mcp`, `vibeue` | `hooks/detect-gaps.sh`, `tools/anim-build/animloco_cli.py`, `tools/anim-build/build/clean_hub/ab_parity_all_frame.py`, `tools/anim-build/build/clean_hub/audit_final_clean_hub.py`, `tools/anim-build/build/clean_hub/clean_room_matrix_pie_gate.py`, `tools/anim-build/build/clean_hub/generate_final_report.py`, `tools/anim-build/editor_port_Guard.py`, `tools/anim-build/safe_ubt_build.py`, `tools/anim-build/sync_animloco_plugin.py`, `tools/anim-build/tests/test_codex_01_gasp_core.py` (+3) | — |

> An additional **44** skills reference only `hooks/yaml-helper.sh` for DSH preflight config resolution; see the [full `yaml-helper.sh` list](#yaml-helper-skills) in Section 3.5.
