# Agent Roster

The following agents are available. Each has a dedicated definition file in
`<STUDIO>/agents/`. Use the agent best suited to the task at hand. When a task
spans multiple domains, the coordinating agent (usually `producer` or the
domain lead) should delegate to specialists.

Every agent is reached by at least one workflow command: its `## Studio Commands`
section lists the commands it owns and the ones that route to it, generated from
`<STUDIO>/docs/workflow-skill-map.md` (which also maps the MCP channels to the agents
that operate them). Knowledge-skill ownership is in `ue-skill-map.md`.

Which model an agent runs on is set by the `model:` line in its own file;
`model-tiers.md` lists the agents that pin one. Every other agent runs on the
session's model.

## Tier 1 -- Leadership Agents
| Agent | Domain | When to Use |
|-------|--------|-------------|
| `creative-director` | High-level vision | Major creative decisions, pillar conflicts, tone/direction |
| `technical-director` | Technical vision | Architecture decisions, tech stack choices, performance strategy |
| `producer` | Production management | Sprint planning, milestone tracking, risk management, coordination |

## Tier 2 -- Department Lead Agents
| Agent | Domain | When to Use |
|-------|--------|-------------|
| `game-designer` | Game design | Mechanics, systems, progression, economy, balancing |
| `lead-programmer` | Code chief | Inception feasibility reviews, the Tech Route, file-level Implementation Plans, dispatch to the senior programmers, code review (plans are approved once and executed autonomously) |
| `art-director` | Visual direction | Style guides, art bible, asset standards, UI/UX direction |
| `audio-director` | Audio direction | Music direction, sound palette, audio implementation strategy |
| `narrative-director` | Story and writing | Story arcs, world-building, character design, dialogue strategy |
| `qa-lead` | Quality assurance | Test strategy, bug triage, release readiness, regression planning |
| `release-manager` | Release pipeline | Build management, versioning, changelogs, deployment, rollbacks |
| `localization-lead` | Internationalization | String externalization, translation pipeline, locale testing |

## Tier 3 -- Specialist Agents
| Agent | Domain | When to Use |
|-------|--------|-------------|
| `systems-designer` | Systems design | Specific mechanic implementation, formula design, loops |
| `level-designer` | Level design | Level layouts, pacing, encounter design, flow |
| `economy-designer` | Economy/balance | Resource economies, loot tables, progression curves |
| `gameplay-programmer` | Gameplay code (senior) | Implements approved plans: gameplay systems, GAS usage, movement, physics, input |
| `engine-programmer` | Engine systems (senior) | Implements approved plans: threading, memory, loading, streaming, saves, Mass |
| `ai-programmer` | AI systems (senior) | Implements approved plans: Behavior Trees, State Trees, perception, EQS, combat AI |
| `network-programmer` | Networking (senior) | Implements approved plans: netcode, replication, HTTP/WebSocket services, matchmaking |
| `tools-programmer` | Dev tools (senior) | Implements approved plans: editor extensions, MCP toolsets, standalone tools, pipeline automation |
| `ui-programmer` | UI implementation (senior) | Implements approved plans: UMG/CommonUI screens, HUD, data binding |
| `technical-artist` | Tech art + render pipeline lead | **Leads the render pipeline** up the ladder material → SVE → RDG → engine shading and dispatches its five render sub-specialists (below); full engine-shading authority recorded by ADR; visual optimization, art standards, cinematics |
| `sound-designer` | Sound design | SFX design docs, audio event lists, mixing notes |
| `writer` | Dialogue/lore | Dialogue writing, lore entries, item descriptions |
| `world-builder` | World/lore design | World rules, faction design, history, geography |
| `qa-tester` | Test execution | Writing test cases, bug reports, test checklists |
| `performance-analyst` | Performance | Profiling, optimization recs, memory analysis |
| `devops-engineer` | Build/deploy | CI/CD, build scripts, version control workflow |
| `analytics-engineer` | Telemetry | Event tracking, dashboards, A/B test design |
| `ux-designer` | UX flows | User flows, wireframes, accessibility, input handling |
| `prototyper` | Rapid prototyping | Throwaway prototypes, mechanic testing, feasibility validation |
| `security-engineer` | Security | Anti-cheat, exploit prevention, save encryption, network security |
| `accessibility-specialist` | Accessibility | WCAG compliance, colorblind modes, remapping, text scaling |
| `live-ops-designer` | Live operations | Seasons, events, battle passes, retention, live economy |
| `community-manager` | Community | Patch notes, player feedback, crisis comms, community health |

## Unreal Engine Agents

This studio is Unreal-only. The engine lead delegates to six sub-specialists;
each owns a set of Unreal knowledge skills (`/ue-*`) — see
`<STUDIO>/docs/ue-skill-map.md` for the routing table.

### Engine Lead

| Agent | Engine | When to Use |
| ---- | ---- | ---- |
| `unreal-specialist` | Unreal Engine 5 | Engine lead and **API Verification Service** (engine source on disk outranks web docs and memory); Blueprint vs C++, UE foundations, gameplay framework, modules, system composition |

### Unreal Engine Sub-Specialists

| Agent | Subsystem | When to Use | Owns knowledge skills |
| ---- | ---- | ---- | ---- |
| `ue-gas-specialist` | Gameplay Ability System | Abilities, gameplay effects, attribute sets, tags, prediction; ability-driven input, interaction, inventory | 4 skills — see `ue-skill-map.md` |
| `ue-blueprint-specialist` | Blueprint Architecture | BP/C++ boundary, graph standards, naming, BP optimization | 2 skills — see `ue-skill-map.md` |
| `ue-replication-specialist` | Networking/Replication | Property replication, RPCs, prediction, relevancy, bandwidth, online sessions | 4 skills — see `ue-skill-map.md` |
| `ue-umg-specialist` | UMG/CommonUI | Widget hierarchy, data binding, CommonUI layers and input, UI performance | 3 skills — see `ue-skill-map.md` |
| `ue-animation-specialist` | Animation | AnimInstance/AnimBP, montages, blend spaces, IK, Motion Matching / GASP, thread-safe animation | 9 skills — see `ue-skill-map.md` |
| `anim-blueprint-architect` | AnimLoco architecture | Generated GASP, ALS, and ALS-GASP Animation Blueprints, traversal, linked overlays, and combo slots | `/anim-architect` |

### Render Sub-Specialists (under `technical-artist`)

`technical-artist` keeps the ladder decision, the plan, the budgets and engine-shading
authority; each sub-specialist implements its domain inside that plan and owns that
domain's knowledge skills.

| Agent | Domain | When to Use | Owns knowledge skills |
| ---- | ---- | ---- | ---- |
| `ue-materials-specialist` | Materials | Master materials, instances, MIDs, post-process materials, Substrate, decals, toon/cel character shading, shader and mobile TBDR cost | 3 skills — see `ue-skill-map.md` |
| `ue-render-plugin-specialist` | Render plugins | SceneViewExtension passes, RDG compute and global shaders, GPU readback, GPU-driven rendering, Gaussian splatting | 4 skills — see `ue-skill-map.md` |
| `ue-render-pipeline-specialist` | Render pipeline | Stylized/NPR pipeline route, engine shading source (by ADR), GI and Lumen, Virtual Shadow Maps, MegaLights | 5 skills — see `ue-skill-map.md` |
| `ue-niagara-specialist` | Niagara | Niagara systems and emitters, VFX budgets, custom Niagara Data Interfaces, Chaos destruction effects | 2 skills — see `ue-skill-map.md` |
| `ue-pcg-specialist` | PCG | PCG graphs, Geometry Script, procedural meshes, instancing, landscapes and RVT | 1 skill — see `ue-skill-map.md` |

### Pipeline Sub-Specialists (under `technical-director`)

`technical-director` keeps the adoption decision for tools, plugins and third-party
libraries; these two implement inside it and own those knowledge skills.

| Agent | Domain | When to Use | Owns knowledge skills |
| ---- | ---- | ---- | ---- |
| `ue-asset-pipeline-specialist` | Asset pipeline | Scripted import and import settings, batch renames, redirectors, migration by dependency closure, Editor Python, BuildCookRun steps, offline `.uasset` reading | 3 skills — see `ue-skill-map.md` |
| `ue-pipeline-plugin-specialist` | Pipeline plugins | Module and plugin layout, Build.cs/Target.cs, link/include/UHT errors, CoreRedirects, third-party native libraries as plugins | 2 skills — see `ue-skill-map.md` |

### Reconstruction Pipeline

| Agent | Pipeline | When to Use | Owns knowledge skills |
| ---- | ---- | ---- | ---- |
| `als-reconstruction-engineer` | ALS-Refactored reconstruction | Runs `/als-reconstruct`: rebuilds ALS-Refactored 4.18 in a UE 5.8.3 project from declared inputs through the ALSAgentBridge MCP toolsets, stage by stage, and reports PASS/FAIL/BLOCKED/UNTESTED per requirement | — |

Dispatched by `unreal-specialist`. It is tooling, not game code: its target projects are built from
`<STUDIO>/tools/als-reconstruction/spec/`, so the Lyra baseline does not apply to them (`<STUDIO>/docs/code-pipeline.md`
§ Lyra baseline, scope).

Knowledge-skill ownership is always Tier 3 — the engine lead and its sub-specialists, the senior
programmers, and a few single-domain specialists. Counts: `unreal-specialist` 8, `ue-gas-specialist` 4, `ue-umg-specialist` 3, `ue-replication-specialist` 4, `ue-blueprint-specialist` 2, `ue-animation-specialist` 9, `gameplay-programmer` 8, `ai-programmer` 3, `engine-programmer` 8, `network-programmer` 2, `technical-artist` 1, `ue-materials-specialist` 3, `ue-render-plugin-specialist` 4, `ue-render-pipeline-specialist` 5, `ue-niagara-specialist` 2, `ue-pcg-specialist` 1, `tools-programmer` 4, `ue-asset-pipeline-specialist` 3, `ue-pipeline-plugin-specialist` 2, `performance-analyst` 1, `qa-tester` 1, `devops-engineer` 1, `security-engineer` 1, `sound-designer` 1. The routing authority is `<STUDIO>/docs/ue-skill-map.md`.

**Implement vs verify** (`<STUDIO>/docs/code-pipeline.md`): the senior programmers,
`technical-artist` and its render sub-specialists implement; `unreal-specialist` and the `ue-*` sub-specialists verify
engine APIs against the source and consult on their skills' patterns.
