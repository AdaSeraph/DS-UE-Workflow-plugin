# Workflow Skill Map

The routing authority for the studio's **workflow commands** — every skill that is
not an Unreal knowledge skill (`/ue-*`, `/ue5-mcp`; those route through
`<STUDIO>/docs/ue-skill-map.md`). It answers three questions for each command:
**which agent owns it**, **which agents it reaches**, and **which MCP channel it
touches** — and, in § MCP channels, which skills and agents each channel serves.
Together with `ue-skill-map.md` it covers all three layers, so no skill, agent or
MCP channel stands alone. `/studio-doctor wiring` keeps this file, the skills and
the agents' *Studio Commands* sections in step.

> **Read one row, not the whole file.** `Grep` for `` `/<command>` `` here.

## The rules this file holds the studio to

1. **Every workflow command has an owner agent** — the agent accountable for the
   command's result and its follow-up. A `studio`-tier command names its owner in
   its own files: either it spawns, gates or briefs the owner during its run, or it
   ends with an **Agent handoff** section that offers the owner the output
   (`Handoff: <owner> spawned | declined | named | not needed`). A `pipeline`-tier
   command (`/als-reconstruct`, `/learn-engine-api`) may not name studio agents
   (`<STUDIO>/docs/skill-portability.md`), so its owner lives here only — and the
   owner agent loads it.
2. **Every agent is reached by at least one command** — as owner or routed. Each
   agent lists those commands in its `## Studio Commands` section; the section is
   derived from this file, never written by hand.
3. **Every MCP channel has a skill that drives it and an agent that operates it.**
   A channel the setup command can turn on (`<STUDIO>/tools/mcp/setup-mcp.sh`) without a row
   here is a FAIL.

**Agents** = every agent the command's files name in backticks, including the
director gates it runs (`<STUDIO>/docs/director-gates/`): the agents it spawns,
gates, briefs or hands off to. Derived from the files, so a change to a skill that
names a new agent must update its row. **MCP** = the channels whose match tokens
(§ MCP channels) appear in the command's files.

## Onboarding & Navigation

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/adopt` | studio | `producer` | `producer` | — |
| `/help` | studio | `producer` | `producer` | — |
| `/lyra-bootstrap` | studio | `lead-programmer` | `gameplay-programmer`, `lead-programmer`, `network-programmer`, `ue-gas-specialist`, `ue-replication-specialist`, `ue-umg-specialist`, `ui-programmer`, `unreal-specialist` | — |
| `/onboard` | studio | `producer` | `producer` | — |
| `/project-stage-detect` | studio | `producer` | `producer` | — |
| `/settings` | studio | `devops-engineer` | `devops-engineer` | — |
| `/setup-mcp` | studio | `tools-programmer` | `tools-programmer` | `epic`, `ue-mcp`, `vibeue`, `als-agent-bridge`, `blueprint-dump`, `anim-dump`, `animloco` |
| `/setup-engine` | studio | `unreal-specialist` | `qa-tester`, `technical-artist`, `ue-blueprint-specialist`, `ue-replication-specialist`, `unreal-specialist` | `ue-mcp` |
| `/start` | studio | `producer` | `producer` | — |

## Game Design

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/balance-check` | studio | `game-designer` | `game-designer` | — |
| `/brainstorm` | studio | `creative-director` | `art-director`, `creative-director`, `producer`, `technical-director` | — |
| `/consistency-check` | studio | `game-designer` | `game-designer` | — |
| `/design-review` | studio | `game-designer` | `ai-programmer`, `audio-director`, `creative-director`, `economy-designer`, `game-designer`, `gameplay-programmer`, `level-designer`, `narrative-director`, `network-programmer`, `performance-analyst`, `qa-lead`, `systems-designer`, `ui-programmer`, `unreal-specialist`, `ux-designer` | — |
| `/design-system` | studio | `game-designer` | `ai-programmer`, `art-director`, `audio-director`, `creative-director`, `economy-designer`, `engine-programmer`, `game-designer`, `gameplay-programmer`, `lead-programmer`, `level-designer`, `narrative-director`, `qa-lead`, `sound-designer`, `systems-designer`, `technical-artist`, `ui-programmer`, `ux-designer`, `world-builder`, `writer` | — |
| `/map-systems` | studio | `technical-director` | `creative-director`, `producer`, `technical-director` | — |
| `/propagate-design-change` | studio | `technical-director` | `technical-director` | — |
| `/quick-design` | studio | `game-designer` | `game-designer` | — |
| `/review-all-gdds` | studio | `game-designer` | `game-designer` | — |

## Art & Assets

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/art-bible` | studio | `art-director` | `art-director`, `technical-artist`, `ux-designer` | — |
| `/asset-audit` | studio | `technical-artist` | `technical-artist`, `technical-director`, `ue-asset-pipeline-specialist` | — |
| `/asset-spec` | studio | `art-director` | `art-director`, `technical-artist` | — |

## UX & Interface

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/ux-design` | studio | `ux-designer` | `accessibility-specialist`, `art-director`, `game-designer`, `narrative-director`, `ui-programmer`, `ux-designer` | — |
| `/ux-review` | studio | `ux-designer` | `art-director`, `ui-programmer`, `ux-designer` | — |

## Architecture

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/architecture-decision` | studio | `technical-director` | `technical-director`, `unreal-specialist` | — |
| `/architecture-review` | studio | `technical-director` | `technical-director`, `unreal-specialist` | — |
| `/create-architecture` | studio | `technical-director` | `lead-programmer`, `technical-director` | — |
| `/create-control-manifest` | studio | `technical-director` | `technical-director` | — |
| `/anim-architect` | studio | `anim-blueprint-architect` | `als-blueprint-architect`, `als-gasp-blueprint-architect`, `anim-blueprint-architect`, `gasp-blueprint-architect`, `ue-animation-specialist`, `ue-blueprint-specialist` | `animloco` |
| `/gasp-architect` | studio | `gasp-blueprint-architect` | `gasp-blueprint-architect`, `ue-animation-specialist`, `ue-blueprint-specialist` | `animloco` |
| `/als-architect` | studio | `als-blueprint-architect` | `als-blueprint-architect`, `ue-animation-specialist`, `ue-blueprint-specialist` | `animloco` |
| `/als-gasp-architect` | studio | `als-gasp-blueprint-architect` | `als-gasp-blueprint-architect`, `ue-animation-specialist`, `ue-blueprint-specialist` | `animloco` |

## Stories & Sprints

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/content-audit` | studio | `producer` | `producer` | — |
| `/create-epics` | studio | `producer` | `producer` | — |
| `/create-stories` | studio | `qa-lead` | `qa-lead` | — |
| `/dev-story` | studio | `lead-programmer` | `ai-programmer`, `engine-programmer`, `gameplay-programmer`, `lead-programmer`, `network-programmer`, `technical-artist`, `technical-director`, `tools-programmer`, `ue-animation-specialist`, `ue-asset-pipeline-specialist`, `ue-blueprint-specialist`, `ue-gas-specialist`, `ue-materials-specialist`, `ue-niagara-specialist`, `ue-pcg-specialist`, `ue-pipeline-plugin-specialist`, `ue-render-pipeline-specialist`, `ue-render-plugin-specialist`, `ue-replication-specialist`, `ue-umg-specialist`, `ui-programmer`, `unreal-specialist` | — |
| `/estimate` | studio | `producer` | `producer` | — |
| `/gate-check` | studio | `producer` | `art-director`, `creative-director`, `game-designer`, `lead-programmer`, `producer`, `qa-lead`, `qa-tester`, `technical-director` | — |
| `/milestone-review` | studio | `producer` | `producer` | — |
| `/retrospective` | studio | `producer` | `producer` | — |
| `/scope-check` | studio | `producer` | `producer` | — |
| `/sprint-plan` | studio | `producer` | `producer` | — |
| `/sprint-status` | studio | `producer` | `producer` | — |
| `/story-done` | studio | `lead-programmer` | `lead-programmer`, `qa-lead` | — |
| `/story-readiness` | studio | `qa-lead` | `qa-lead` | — |

## Code Quality

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/code-review` | studio | `lead-programmer` | `lead-programmer`, `qa-tester`, `ue-gas-specialist`, `unreal-specialist` | — |
| `/perf-profile` | studio | `performance-analyst` | `performance-analyst` | — |
| `/reverse-document` | studio | `lead-programmer` | `lead-programmer` | — |
| `/security-audit` | studio | `security-engineer` | `security-engineer` | — |
| `/tech-debt` | studio | `lead-programmer` | `lead-programmer` | — |

## QA & Testing

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/bug-report` | studio | `qa-lead` | `qa-lead` | — |
| `/bug-triage` | studio | `qa-lead` | `qa-lead` | — |
| `/playtest-report` | studio | `creative-director` | `creative-director` | — |
| `/qa-plan` | studio | `qa-lead` | `qa-lead` | — |
| `/regression-suite` | studio | `qa-lead` | `qa-lead` | — |
| `/smoke-check` | studio | `qa-lead` | `qa-lead` | — |
| `/soak-test` | studio | `qa-lead` | `qa-lead` | — |
| `/test-evidence-review` | studio | `qa-lead` | `qa-lead` | — |
| `/test-flakiness` | studio | `qa-lead` | `qa-lead` | — |
| `/test-helpers` | studio | `qa-tester` | `qa-tester` | — |
| `/test-setup` | studio | `qa-tester` | `qa-tester` | — |

## Release & Live

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/changelog` | studio | `release-manager` | `release-manager` | — |
| `/day-one-patch` | studio | `release-manager` | `lead-programmer`, `qa-lead`, `qa-tester`, `release-manager` | — |
| `/hotfix` | studio | `lead-programmer` | `lead-programmer`, `producer`, `qa-lead`, `qa-tester`, `technical-director` | — |
| `/launch-checklist` | studio | `release-manager` | `release-manager` | — |
| `/localize` | studio | `localization-lead` | `localization-lead` | — |
| `/patch-notes` | studio | `release-manager` | `release-manager` | — |
| `/release-checklist` | studio | `release-manager` | `release-manager` | — |

## Prototyping

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/prototype` | studio | `prototyper` | `creative-director`, `prototyper` | — |
| `/vertical-slice` | studio | `prototyper` | `creative-director`, `prototyper` | — |

## Team Orchestration

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/team-audio` | studio | `audio-director` | `accessibility-specialist`, `audio-director`, `gameplay-programmer`, `sound-designer`, `technical-artist`, `unreal-specialist`, `writer` | — |
| `/team-combat` | studio | `game-designer` | `ai-programmer`, `game-designer`, `gameplay-programmer`, `qa-tester`, `sound-designer`, `technical-artist`, `ue-gas-specialist`, `unreal-specialist`, `writer` | — |
| `/team-level` | studio | `level-designer` | `accessibility-specialist`, `art-director`, `level-designer`, `narrative-director`, `qa-tester`, `systems-designer`, `technical-artist`, `ue-pcg-specialist`, `world-builder`, `writer` | — |
| `/team-live-ops` | studio | `live-ops-designer` | `analytics-engineer`, `community-manager`, `economy-designer`, `live-ops-designer`, `narrative-director`, `writer` | — |
| `/team-narrative` | studio | `narrative-director` | `art-director`, `level-designer`, `localization-lead`, `narrative-director`, `world-builder`, `writer` | — |
| `/team-polish` | studio | `performance-analyst` | `engine-programmer`, `performance-analyst`, `qa-tester`, `sound-designer`, `technical-artist`, `tools-programmer`, `ue-materials-specialist`, `ue-niagara-specialist`, `ue-render-pipeline-specialist`, `ue-render-plugin-specialist`, `writer` | — |
| `/team-qa` | studio | `qa-lead` | `qa-lead`, `qa-tester`, `writer` | — |
| `/team-release` | studio | `release-manager` | `analytics-engineer`, `community-manager`, `devops-engineer`, `localization-lead`, `network-programmer`, `performance-analyst`, `producer`, `qa-lead`, `release-manager`, `security-engineer`, `technical-director`, `ue-pipeline-plugin-specialist`, `writer` | — |
| `/team-ui` | studio | `ux-designer` | `accessibility-specialist`, `art-director`, `ue-umg-specialist`, `ui-programmer`, `ux-designer`, `writer` | — |

## Engine & Framework Tooling

| Command | Tier | Owner | Agents | MCP |
|---|---|---|---|---|
| `/als-reconstruct` | pipeline | `als-reconstruction-engineer` | — | `als-agent-bridge` |
| `/learn-engine-api` | pipeline | `unreal-specialist` | — | — |
| `/skill-hunt` | studio | `tools-programmer` | `lead-programmer`, `tools-programmer` | — |
| `/skill-improve` | studio | `tools-programmer` | `tools-programmer` | — |
| `/skill-test` | studio | `tools-programmer` | `tools-programmer` | — |
| `/studio-doctor` | studio | `tools-programmer` | `tools-programmer` | `epic`, `ue-mcp`, `anim-dump`, `animloco` |

## MCP channels

The repository ships with no enabled MCP configuration (`cordis.patch.yml` pre-declares three disabled HTTP rows; see `<STUDIO>/tools/mcp/README.md`); each
developer turns a channel on locally. **Match** lists the tokens (extended regex,
any of them) that mark a file as touching the channel — the *Skills* column is
every skill whose files match, derived, knowledge skills included. **Agents** are
the agents that operate the channel; each carries it on the `MCP channels:` line
of its *Studio Commands* section. A live editor reached over MCP is one shared,
mutable resource: parallel agents may read it, only one mutates it at a time
(`<STUDIO>/docs/coordination-rules.md`, Parallel Task Protocol rule 5).

| Channel | Match | Set up by | Skills | Agents |
|---|---|---|---|---|
| `epic` | `unreal-mcp`, `ModelContextProtocol`, `call_tool`, `list_toolsets` | `bash <STUDIO>/tools/mcp/setup-mcp.sh epic` | `/setup-mcp`, `/studio-doctor`, `/ue-editor-tools`, `/ue-gameplay-framework`, `/ue-gasp-asset-migration`, `/ue-gasp-rebuild`, `/ue-k2node-custom-nodes`, `/ue-lyra-interaction`, `/ue-materials-rendering`, `/ue-mcp-skill-sync`, `/ue-module-build-system`, `/ue-niagara-effects`, `/ue-performance-optimization`, `/ue-procedural-generation`, `/ue-save-game-system`, `/ue-sequencer-cinematics`, `/ue-testing-debugging`, `/ue-toolset-authoring`, `/ue-ui-umg-slate`, `/ue5-mcp` | `tools-programmer`, `unreal-specialist`, `ue-blueprint-specialist`, `ue-asset-pipeline-specialist` |
| `ue-mcp` | `ue-mcp[^-]` | `bash <STUDIO>/tools/mcp/setup-mcp.sh ue-mcp` | `/setup-engine`, `/setup-mcp`, `/studio-doctor`, `/ue-animation-system`, `/ue-editor-tools`, `/ue-niagara-effects`, `/ue-testing-debugging`, `/ue5-mcp` | `tools-programmer`, `unreal-specialist`, `ue-blueprint-specialist`, `technical-artist`, `ue-animation-specialist`, `ue-niagara-specialist`, `ue-asset-pipeline-specialist` |
| `vibeue` | `VibeUE` | `bash <STUDIO>/tools/mcp/setup-mcp.sh vibeue` (after `epic`) | `/setup-mcp`, `/ue5-mcp` | `tools-programmer`, `unreal-specialist` |
| `als-agent-bridge` | `ALSAgentBridge` | `<STUDIO>/tools/als-reconstruction/procedures/README.md` (bootstrap) | `/als-reconstruct`, `/setup-mcp` | `als-reconstruction-engineer` |
| `blueprint-dump` | `BlueprintDumpTool` | `bash <STUDIO>/tools/mcp/setup-mcp.sh blueprint-dump` (copies `<STUDIO>/tools/unreal-plugins/BlueprintDumpTool`; console commands, reached by hand, by Epic's Python or by `anim-dump`) | `/setup-mcp`, `/ue-animation-system`, `/ue5-mcp` | `ue-animation-specialist`, `ue-blueprint-specialist`, `tools-programmer` |
| `anim-dump` | `anim-dump`, `dump_chooser_table`, `DumpAnimBP` | `bash <STUDIO>/tools/mcp/setup-mcp.sh anim-dump` (after `blueprint-dump`; clones chongdashu/unreal-mcp at its pin and patches it — `<STUDIO>/tools/anim-dump/INSTALL.md`; opt-in, read-only, UNTESTED until its step 6) | `/setup-mcp`, `/studio-doctor`, `/ue-animation-system`, `/ue-gasp-motion-matching-data`, `/ue5-mcp` | `ue-animation-specialist`, `ue-blueprint-specialist`, `tools-programmer` |
| `blueprint-reader` | `blueprint-reader`, `Blueprint Reader` | nothing to set up — offline, `<STUDIO>/tools/blueprint-reader/` | `/ue-uasset-forensics`, `/ue5-mcp` | `ue-blueprint-specialist`, `tools-programmer` |
| `animloco` | `AnimLoco`, `animloco`, `AnimBuildRuntime`, `AnimBuildEditor`, `combat_combo_toolset`, `als-blueprint-architect`, `als-gasp-blueprint-architect` | `bash <STUDIO>/tools/mcp/setup-mcp.sh animloco --project <UPROJECT> --port <port> (copy or junction)` | `/als-architect`, `/als-gasp-architect`, `/anim-architect`, `/gasp-architect`, `/setup-mcp`, `/studio-doctor`, `/ue-als-blueprint-architecture`, `/ue-animation-system`, `/ue-animation-transition-math`, `/ue-gasp-animgraph-warping`, `/ue-gasp-data-contracts`, `/ue-gasp-motion-matching-data`, `/ue-gasp-rebuild`, `/ue5-mcp` | `anim-blueprint-architect`, `ue-animation-specialist`, `ue-blueprint-specialist`, `als-blueprint-architect`, `als-gasp-blueprint-architect`, `gasp-blueprint-architect` |

Install the set for the project's engine in one command: `bash <STUDIO>/tools/mcp/install-studio-mcp.sh`
(= `setup-mcp.sh install`; `--with-anim-dump`, `--channels`, `--dry-run`). Field manual for driving any of them: `/ue5-mcp` (§0 Epic, §0b ue-mcp,
`references/vibeue.md`). Reading Blueprints, AnimBPs and Chooser Tables as text, and
proving a rebuild: `references/blueprint-distillation.md`. Other Unreal MCP servers reviewed and **not** wired:
`<STUDIO>/skills/ue5-mcp/references/mcp-server-landscape.md`.
