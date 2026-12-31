# Available Skills (Slash Commands)

169 slash commands: 84 workflow skills organized by phase, plus 85 Unreal Engine
knowledge skills. Type `/` in DeepSeek Harness to access any of them. The machine-readable
inventory of all of them (tier, risk, provenance, verification) is
`<STUDIO>/docs/skills-index.json` — regenerate with `bash <STUDIO>/skills/studio-doctor/gen-index.sh`. Which agent owns
each workflow command, which agents it reaches and which MCP channels it touches:
`<STUDIO>/docs/workflow-skill-map.md`.

## Onboarding & Navigation

| Command | Purpose |
|---------|---------|
| `/start` | First-time onboarding — asks where you are, then guides you to the right workflow |
| `/help` | Context-aware "what do I do next?" — reads current stage and surfaces the required next step |
| `/project-stage-detect` | Full project audit — detect phase, identify existence gaps, recommend next steps |
| `/setup-engine` | Pin the Unreal Engine version and C++/Blueprint balance, detect knowledge gaps, populate version-aware reference docs |
| `/lyra-bootstrap` | Write the Lyra architecture into a blank C++ project (route B): framework plugins, Experiences/PawnData/init chain, input, UI layers, then GAS the Lyra way — staged, `/ue-build`-gated, with a class map |
| `/adopt` | Brownfield format audit — checks internal structure of existing GDDs/ADRs/stories, produces migration plan |
| `/setup-mcp` | Install or check the studio's Unreal MCP channels from DeepSeek Harness — picks the set for the engine (5.8+: Epic + VibeUE + BlueprintDumpTool; 5.4–5.7: ue-mcp + BlueprintDumpTool; `--with-anim-dump`), shows the dry-run plan, installs after one approval |
| `/settings` | View or change project config — effective merged values, or set locally in `project.local.yaml` with `--local` |

## Game Design

| Command | Purpose |
|---------|---------|
| `/brainstorm` | Guided ideation using professional studio methods (MDA, SDT, Bartle, verb-first) |
| `/map-systems` | Decompose game concept into systems, map dependencies, prioritize design order |
| `/design-system` | Guided, section-by-section GDD authoring for a single game system |
| `/quick-design` | Lightweight design spec for small changes — tuning, tweaks, minor additions |
| `/review-all-gdds` | Cross-GDD consistency and game design holism review across all design docs |
| `/propagate-design-change` | When a GDD is revised, find affected ADRs and produce an impact report |

## Art & Assets

| Command | Purpose |
|---------|---------|
| `/art-bible` | Guided, section-by-section Art Bible authoring — creates visual identity spec before asset production begins |
| `/asset-spec` | Generate per-asset visual specifications and AI generation prompts from GDDs, level docs, or character profiles |
| `/asset-audit` | Audit assets for naming conventions, file size budgets, and pipeline compliance |

## UX & Interface Design

| Command | Purpose |
|---------|---------|
| `/ux-design` | Guided section-by-section UX spec authoring (screen/flow, HUD, or pattern library) |
| `/ux-review` | Validate UX specs for GDD alignment, accessibility, and pattern compliance |

## Architecture

| Command | Purpose |
|---------|---------|
| `/anim-architect` | Coordinate cross-architecture AnimLoco work, physical isolation, and full compile/dependency/PIE matrix acceptance |
| `/gasp-architect` | Build and verify native GASP Motion Matching, PoseSearch, warping, traversal, and runtime evidence |
| `/als-architect` | Build and verify native ALS state machines, curves, BlendSpaces, overlays, IK, camera, and action extensions |
| `/als-gasp-architect` | Build and verify the native ALS-GASP hybrid with a GASP Motion Matching base and linked overlay layers |
| `/create-architecture` | Guided authoring of the master architecture document |
| `/architecture-decision` | Create an Architecture Decision Record (ADR) |
| `/architecture-review` | Validate all ADRs for completeness, dependency ordering, and GDD coverage |
| `/create-control-manifest` | Generate flat programmer rules sheet from accepted ADRs |

## Stories & Sprints

| Command | Purpose |
|---------|---------|
| `/create-epics` | Translate GDDs + ADRs into epics — one per architectural module |
| `/create-stories` | Break a single epic into implementable story files |
| `/dev-story` | Read a story and implement it — routes to the correct programmer agent |
| `/sprint-plan` | Generate or update a sprint plan; initializes sprint-status.yaml |
| `/sprint-status` | Fast 30-line sprint snapshot (reads sprint-status.yaml) |
| `/story-readiness` | Validate a story is implementation-ready before pickup (READY/NEEDS WORK/BLOCKED) |
| `/story-done` | 8-phase completion review after implementation; updates story file, surfaces next story |
| `/estimate` | Structured effort estimate with complexity, dependencies, and risk breakdown |

## Reviews & Analysis

| Command | Purpose |
|---------|---------|
| `/design-review` | Review a game design document for completeness and consistency |
| `/code-review` | Architectural code review for a file or changeset |
| `/balance-check` | Analyze game balance data, formulas, and config — flag outliers |
| `/content-audit` | Audit GDD-specified content counts against implemented content |
| `/scope-check` | Analyze feature or sprint scope against original plan, flag scope creep |
| `/perf-profile` | Structured performance profiling with bottleneck identification |
| `/tech-debt` | Scan, track, prioritize, and report on technical debt |
| `/gate-check` | Validate readiness to advance between development phases (PASS/CONCERNS/NOT ASSESSED/FAIL) |
| `/consistency-check` | Scan all GDDs against the entity registry to detect cross-document inconsistencies (stats, names, rules that contradict each other) |
| `/security-audit` | Audit the game for security vulnerabilities: save tampering, cheat vectors, network exploits, data exposure, and input validation gaps |

## QA & Testing

| Command | Purpose |
|---------|---------|
| `/qa-plan` | Generate a QA test plan for a sprint or feature |
| `/smoke-check` | Run critical path smoke test gate before QA hand-off |
| `/soak-test` | Generate a soak test protocol for extended play sessions |
| `/regression-suite` | Map test coverage to GDD critical paths, identify fixed bugs without regression tests |
| `/test-setup` | Scaffold the Unreal Automation test module and CI/CD pipeline |
| `/test-helpers` | Generate Unreal Automation test helper headers in the test module |
| `/test-evidence-review` | Quality review of test files and manual evidence documents |
| `/test-flakiness` | Detect non-deterministic (flaky) tests from CI run logs |
| `/skill-test` | Validate skill files for structural compliance and behavioral correctness |
| `/skill-improve` | Improve a skill using a test-fix-retest loop — diagnose, propose fix, rewrite, verify |

## Production

| Command | Purpose |
|---------|---------|
| `/milestone-review` | Review milestone progress and generate status report |
| `/retrospective` | Run a structured sprint or milestone retrospective |
| `/bug-report` | Create a structured bug report |
| `/bug-triage` | Read all open bugs, re-evaluate priority vs. severity, assign owner and label |
| `/reverse-document` | Generate design or architecture docs from existing implementation |
| `/playtest-report` | Generate a structured playtest report or analyze existing playtest notes |

## Release

| Command | Purpose |
|---------|---------|
| `/release-checklist` | Generate and validate a pre-release checklist for the current build |
| `/launch-checklist` | Complete launch readiness validation across all departments |
| `/changelog` | Auto-generate changelog from git commits and sprint data |
| `/patch-notes` | Generate player-facing patch notes from git history and internal data |
| `/hotfix` | Emergency fix workflow with audit trail, bypassing normal sprint process |
| `/day-one-patch` | Prepare a focused day-one patch for known issues discovered after gold master but before or at public launch |

## Creative & Content

| Command | Purpose |
|---------|---------|
| `/prototype` | Concept prototype — throwaway build right after brainstorm to validate core idea (Phase 1) |
| `/vertical-slice` | Pre-Production validation — production-quality end-to-end build before committing to Production (Phase 4) |
| `/onboard` | Generate contextual onboarding document for a new contributor or agent |
| `/localize` | Localization workflow: string extraction, validation, translation readiness |

## Studio Tooling

Health and growth of the agent layer itself, plus the engine-source verification path.

| Command | Purpose |
|---------|---------|
| `/learn-engine-api` | Read the local engine source to learn post-cutoff APIs (`learn`), fix code from compiler diagnostics (`fix`), and reconcile the engine path and version pin (`doctor`) |
| `/studio-doctor` | Health check for the agent layer: unreachable skill dirs, foreign-convention regressions, dead paths, portability, engine pin, hook wiring, index drift, knowledge-skill routing |
| `/skill-hunt` | Search public skill registries, dedupe against the local library, vet for injection / engine version / dead paths, and absorb in project format — also fills Implementation Plan §5 gaps |

## Reconstruction Pipelines

Rebuild an existing Unreal plugin's content architecture in a project of its own, from a spec, through MCP, and verify
it against the original. Tooling: outside the game code pipeline and the Lyra baseline (`code-pipeline.md` § Lyra
baseline, *Scope*).

| Command | Purpose |
|---------|---------|
| `/als-reconstruct` | Rebuild ALS-Refactored 4.18 in a clean UE 5.8.3 project from declared inputs through the ALSAgentBridge MCP toolsets, stage by stage with checkpoints, then verify it structurally and at runtime against the reference (run by `als-reconstruction-engineer`; procedures in `<STUDIO>/tools/als-reconstruction/procedures/`) |

## Unreal Engine Knowledge Skills

Expertise, not workflow: these skills produce no artifact and no verdict, and —
per the portability contract (`<STUDIO>/docs/skill-portability.md`) — carry no
studio routing themselves. They load automatically when the conversation matches
their triggers, are preloaded by their owning agent, and are passed to spawned
agents by `/dev-story` (through the Domain → Skill Loading Table in
`<STUDIO>/docs/code-pipeline.md`), `/code-review`, `/architecture-decision`, the
`team-*` pipelines and others. Type one directly to ask it a question (e.g.
`/ue-gameplay-abilities why won't my ability activate?`). Ownership, consumers,
dispatchers and tiers: `<STUDIO>/docs/ue-skill-map.md`. Grouped by owner:

| Command | Domain | Owner |
|---------|--------|-------|
| `/ue-actor-component-architecture` | Actor / Component lifecycle, composition, interfaces, spawning | `unreal-specialist` |
| `/ue-cpp-foundations` | UE C++ core — reflection macros, containers, delegates, GC, smart pointers, subsystems | `unreal-specialist` |
| `/ue-game-features` | Game Feature plugins, GameFeatureActions, modular gameplay components, init states | `unreal-specialist` |
| `/ue-gameplay-cameras` | Gameplay cameras — camera manager, view targets, spring arm, modifiers, shakes, cine cameras, Gameplay Camera System (under Lyra's camera modes; `quodsoler-5.8`) ⚠️ | `unreal-specialist` |
| `/ue-gameplay-framework` | GameMode, GameState, PlayerController, PlayerState, Pawn, GameInstance — authority and presence; mechanic playbook (`scenario-gameplay`, read inside Lyra) | `unreal-specialist` |
| `/ue-lyra-experiences` | Lyra experiences, PawnData, InitState, Teams, camera modes, GameplayMessage | `unreal-specialist` |
| `/ue-module-build-system` | Build.cs / Target.cs, modules, plugins, link, include and UHT errors, CoreRedirects | `ue-pipeline-plugin-specialist` |
| `/ue-project-context` | Creates and updates the project context document other skills read first | `unreal-specialist` |
| `/ue-rpg-fullstack-architecture` | System composition — GAS + State Tree + Motion Matching + MVVM/CommonUI in one project | `unreal-specialist` |
| `/ue-gameplay-abilities` | Gameplay Ability System — abilities, effects, attributes, damage, cues, phases | `ue-gas-specialist` |
| `/ue-lyra-input` | Enhanced Input in the Lyra stack — input configs and tags, rebinding, ability input binding | `ue-gas-specialist` |
| `/ue-lyra-interaction` | Interaction — interactables, prompts, pickups, hold-to-interact through GAS | `ue-gas-specialist` |
| `/ue-lyra-inventory-equipment` | Inventory, equipment, items, weapons, ammo, quick bar | `ue-gas-specialist` |
| `/ue-lyra-ui` | CommonUI / Lyra UI — layers, activatable widgets, UIExtension, HUD, indicators, settings | `ue-umg-specialist` |
| `/ue-ui-umg-slate` | UMG and Slate fundamentals — UserWidget, Slate widgets, bindings, CommonUI basics, Widget Blueprint layout | `ue-umg-specialist` |
| `/ue-umg-ui` | UMG game UI in C++ — BindWidget, world-space widgets, damage numbers, HUD updates | `ue-umg-specialist` |
| `/ue-common-user-online` | CommonUser / online — login, privileges, sessions, OSS/OSSv2, EOS, Steam | `ue-replication-specialist` |
| `/ue-gasp-multiplayer-replication` | Game Animation Sample in multiplayer — simulated proxies, traversal and montage replication | `ue-replication-specialist` |
| `/ue-network-replication` | Replicated properties, RepNotify, DOREPLIFETIME conditions, RPCs, authority checks | `ue-replication-specialist` |
| `/ue-networking-replication` | Multiplayer networking — net roles, server/client authority, prediction, relevancy | `ue-replication-specialist` |
| `/ue-k2node-custom-nodes` | Custom Blueprint nodes in C++ — UK2Node subclasses that expand at compile time | `ue-blueprint-specialist` |
| `/ue-unlua` | UnLua scripting — moving Blueprint logic to Lua, hot reload, bindings | `ue-blueprint-specialist` |
| `/ue-animation-system` | Animation — AnimInstance, montages, blend spaces, state machines, notifies, IK, linked layers, IK retargeting; technical-animation workflow (`scenario-animation`), ue-mcp Control Rig sessions | `ue-animation-specialist` |
| `/ue-animation-transition-math` | Transition math — inertialization, dead blending, root motion vs code-driven displacement | `ue-animation-specialist` |
| `/ue-als-blueprint-architecture` | Native ALS Blueprint state machines, curves, BlendSpaces, overlays, IK, and action extensions | `ue-animation-specialist` |
| `/ue-als-gasp-hybrid-architecture` | Native ALS-GASP hybrid boundary between Motion Matching locomotion and linked overlay layers | `ue-animation-specialist` |
| `/ue-anim-capability-extension` | Native incremental animation capabilities (Slide, Roll, traversal, aim) and semantic clip queries | `ue-animation-specialist` |
| `/ue-anim-morphology-generalization` | Geometry- and motion-based rig morphology and semantic slots across biped, quadruped/multileg, and limbless aquatic rigs | `ue-animation-specialist` |
| `/ue-gasp-animgraph-warping` | GASP AnimGraph topology and warping — stride/orientation warping, BlendStack, symptom table | `ue-animation-specialist` |
| `/ue-gasp-asset-migration` | Migrating the GASP animation stack by dependency closure, with headless validation | `ue-asset-pipeline-specialist` |
| `/ue-gasp-cpp-performance` | GASP thread-safe C++ animation update, game-thread cost | `ue-animation-specialist` |
| `/ue-gasp-data-contracts` | GASP data contracts — the interface + structs that decouple animation from the movement backend | `ue-animation-specialist` |
| `/ue-gasp-motion-matching-data` | Motion Matching data — PoseSearch schemas, database splits, Chooser tables | `ue-animation-specialist` |
| `/ue-gasp-overlay-layering` | GASP weapon/prop overlay layering over Motion Matching | `ue-animation-specialist` |
| `/ue-gasp-rebuild` | GASP build order — six staged, verifiable phases from assets to a playable locomotion character | `ue-animation-specialist` |
| `/ue-procedural-terrain-animation` | Runtime terrain-adaptive traversal geometry — spline bridges, ladders, ramps | `ue-animation-specialist` |
| `/ue-action-system` | Lightweight GAS-like action/buff system — actions, effects, attributes, tag gating | `gameplay-programmer` |
| `/ue-character-movement` | CharacterMovementComponent — movement modes, custom movement, network prediction | `gameplay-programmer` |
| `/ue-cpp-shooter-framework` | C++ third-person shooter — character, weapons, items, enemy BT AI (non-GAS) | `gameplay-programmer` |
| `/ue-gasp-mover-pipeline` | Mover simulation layer — movement modes, transitions, input/sync state, rollback | `gameplay-programmer` |
| `/ue-input-system` | Enhanced Input — actions, mapping contexts, triggers, modifiers, player input setup | `gameplay-programmer` |
| `/ue-physics-collision` | Collision, traces, physics simulation, physical interactions | `gameplay-programmer` |
| `/ue-projectiles` | Projectiles and ranged attacks — ProjectileMovement, collision, pooling | `gameplay-programmer` |
| `/ue-spawning-gamemode` | GameMode-driven spawning — spawn directors, weighted tables, data-driven content | `gameplay-programmer` |
| `/ue-ai-combat-behavior` | Combat AI wired to an ability/action system — custom BT tasks/services/decorators, EQS contexts | `ai-programmer` |
| `/ue-ai-navigation` | AI — AIController, Behavior Tree, Blackboard, perception, EQS, State Tree, Smart Objects, NavMesh | `ai-programmer` |
| `/ue-state-trees` | State Tree — tasks, conditions, evaluators, schemas, transitions | `ai-programmer` |
| `/ue-async-threading` | Async and threading — Tasks, TaskGraph, ParallelFor, futures, locks, game-thread dispatch | `engine-programmer` |
| `/ue-controlflows` | ControlFlows plugin — sequencing multi-step async work without callback nesting | `engine-programmer` |
| `/ue-data-assets-tables` | Data Assets, Data Tables, soft references, Asset Manager, async loading | `engine-programmer` |
| `/ue-mass-entity` | Mass Entity — fragments, processors, observers, crowds | `engine-programmer` |
| `/ue-memory-stack` | FMemStack / FMemMark — per-thread scratch allocation for hot paths | `engine-programmer` |
| `/ue-save-game-system` | Save/load of progress and world state — save subsystem, USaveGame, actor state | `engine-programmer` |
| `/ue-serialization-savegames` | Serialization — FArchive, custom Serialize, versioning, save persistence | `engine-programmer` |
| `/ue-thirdparty-library` | Prebuilt native libraries as plugins — external modules, runtime DLL staging | `ue-pipeline-plugin-specialist` |
| `/ue-world-level-streaming` | World Partition, level streaming, travel, data layers, level instances; level and open-world building (`scenario-world-building`) | `engine-programmer` |
| `/ue-http-json` | HTTP/REST, SSE streaming, uploads and JSON serialization for external services | `network-programmer` |
| `/ue-websocket-tcp` | WebSocket clients/servers, raw TCP sockets, custom protocols, heartbeat and reconnect | `network-programmer` |
| `/ue-engine-shader-modification` | Engine shading source — custom shading models, G-buffer packing, engine forks (ADR first) | `ue-render-pipeline-specialist` |
| `/ue-gaussian-splatting-renderer` | Gaussian splatting and massive point datasets rendered inside UE | `ue-render-plugin-specialist` |
| `/ue-gpu-driven-rendering` | GPU-driven rendering — indirect draw, compute culling, bindless (the architecture under Nanite) | `ue-render-plugin-specialist` |
| `/ue-materials-rendering` | Materials, instances, MIDs, post-process materials, render targets, decals; material-asset authoring and Substrate; master-material kits, texture compression, lighting units and exposure (`scenario-materials`, `scenario-lighting-rendering`) | `ue-materials-specialist` |
| `/ue-megalights` | MegaLights — many shadow-casting lights, stochastic sampling, cost model | `ue-render-pipeline-specialist` |
| `/ue-mobile-tbdr-perf` | Tile-based (mobile/Quest) GPU reasoning and shader-level optimization | `ue-materials-specialist` |
| `/ue-niagara-compute-integration` | Niagara consuming custom RDG compute buffers | `ue-niagara-specialist` |
| `/ue-niagara-effects` | Niagara VFX from C++ — systems, components, parameters, pooling; effect design and critique, Chaos destruction (`scenario-vfx`), editor authoring via ue-mcp | `ue-niagara-specialist` |
| `/ue-procedural-generation` | Procedural generation — PCG, procedural meshes, Geometry Script, instancing, splines, noise, landscapes and RVT | `ue-pcg-specialist` |
| `/ue-rdg-compute-shaders` | RDG compute / global shaders, parameter structs, GPU readback | `ue-render-plugin-specialist` |
| `/ue-realtime-gi-landscape` | Real-time GI strategy — where Lumen sits among GI techniques | `ue-render-pipeline-specialist` |
| `/ue-scene-view-extension` | SceneViewExtension render passes — post-process, G-buffer reads, screen-space effects | `ue-render-plugin-specialist` |
| `/ue-sequencer-cinematics` | Sequencer, cinematics, cameras, sequencer events, Movie Render Queue; editor-side camera moves, black-render triage, bindings; trailer production, Movie Render Graph (`scenario-cinematics`) | `technical-artist` |
| `/ue-stylized-render-pipeline` | Stylized / NPR render pipeline direction — the escalation ladder material → SVE → RDG → engine shading | `ue-render-pipeline-specialist` |
| `/ue-toon-character-shading` | Character cel/toon shading craft — faces, silhouettes, anime read | `ue-materials-specialist` |
| `/ue-virtual-shadow-maps` | Virtual Shadow Maps internals and diagnosis | `ue-render-pipeline-specialist` |
| `/ue-editor-tools` | Editor extensions — utility widgets, detail customization, editor modes, UToolMenus; scripted import and content organisation; execution channels and bulk import/packaging (`scenario-expert`, `scenario-pipeline-automation`, toolkit in `<STUDIO>/tools/scenario-unreal/`) | `ue-asset-pipeline-specialist` |
| `/ue-mcp-skill-sync` | Syncing local skills to and from editor AgentSkill assets over MCP, and authoring Agent Skills (UAsset or Python) | `tools-programmer` |
| `/ue-slate-standalone-program` | Standalone desktop programs on UE — Program targets and a hand-written Slate loop | `tools-programmer` |
| `/ue-toolset-authoring` | MCP toolsets that build assets — AICallable UFUNCTIONs, Python tool registration, Epic's toolset conventions and tests | `tools-programmer` |
| `/ue-uasset-forensics` | Reading .uasset binaries without the editor — graphs, components, dependencies, tooltips | `ue-asset-pipeline-specialist` |
| `/ue5-mcp` | Driving UE through MCP — Epic's call_tool dispatch and setup, the optional ue-mcp server (§0b), gotchas, silent-fail edges, crash patterns, scene and Blueprint edits | `tools-programmer` |
| `/ue-performance-optimization` | Runtime performance — bottleneck diagnosis and project audits, then Significance Manager, tick management, pooling; frame-rate rescue with captures and Insights (`scenario-performance`) | `performance-analyst` |
| `/ue-testing-debugging` | Automation, functional and spec tests, logging, debugging tools, crash reports and in-editor diagnostics | `qa-tester` |
| `/ue-build` | UBT compile + Automation test gate with error triage — the code-story verification loop | `devops-engineer` |
| `/ue-anti-cheat-surface` | UE attack surface and server-authority design constraints | `security-engineer` |
| `/ue-audio-system` | Audio — UAudioComponent, SoundCue, MetaSound, attenuation, submix, concurrency | `sound-designer` |

## Team Orchestration

Coordinate multiple agents on a single feature area:

| Command | Coordinates |
|---------|-------------|
| `/team-combat` | game-designer + gameplay-programmer + ai-programmer + technical-artist + sound-designer + qa-tester |
| `/team-narrative` | narrative-director + writer + world-builder + level-designer |
| `/team-ui` | ux-designer + ui-programmer + art-director + accessibility-specialist |
| `/team-release` | release-manager + qa-lead + devops-engineer + producer |
| `/team-polish` | performance-analyst + technical-artist + sound-designer + qa-tester |
| `/team-audio` | audio-director + sound-designer + technical-artist + gameplay-programmer |
| `/team-level` | level-designer + narrative-director + world-builder + art-director + systems-designer + qa-tester |
| `/team-live-ops` | live-ops-designer + economy-designer + community-manager + analytics-engineer |
| `/team-qa` | qa-lead + qa-tester + gameplay-programmer + producer |

## Overlap with DeepSeek Harness's bundled skills

DeepSeek Harness ships its own skills, and one name collides with CCGS's.

| You type | You get | Use it for |
|---------|---------|-----------|
| `/code-review` | **CCGS's** — project skills take the bare name | Architectural review against this project's coding standards, SOLID, testability and the control manifest. Knows about ADRs, stories and `docs/architecture/`. |
| `/review` | **DeepSeek Harness's bundled** review — the alias of its `/code-review`, which CCGS's skill shadows | Reviewing a pull request or a plain diff for correctness bugs, with no knowledge of CCGS's design documents or gates. |

Both are useful; they answer different questions. Reach for the CCGS one during
`/dev-story` and before `/story-done`, because it checks the things the gates
later check. Reach for the bundled one when you want a general review of a diff
that has nothing to do with a story.

CCGS does **not** turn the bundled skills off. `disableBundledSkills` would
remove all of them, including `/debug`, `/security-review` and `/simplify`,
which are worth keeping. If you want a bundled skill hidden, use
DSH plugin/skill configuration (upstream `settings.local.json` removed in v2.0.0) rather than disabling
the whole set.
