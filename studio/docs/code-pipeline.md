# Code Pipeline v2 — Inception → Architecture → Plan → Dispatch → Implement → Verify

> The code-side workflow for the studio (Unreal-only, C++ — resolve the project's
> engine and module identity per `skill-portability.md` §2, never assume the last
> project's values). Upgraded 2026-07-17: inception feasibility gate,
> plan-approval mode, senior skill-integrated implementation, source-verified
> engine APIs, build/test closed loop. Design-side workflow:
> `<STUDIO>/workflow-docs/WORKFLOW-GUIDE.md`.
>
> **2026-08-09 增补**：强制停 / 代码化质量门 / 只追加事件日志（机制取自
> `a5c-ai/babysitter`，**不装该插件**）见 `<STUDIO>/docs/run-journal.md`；
> PLAN 阶段的 skill 缺口检索见 `/skill-hunt`。

## The Loop

```
INCEPTION      concept / GDD forming (立项)
               lead-programmer issues the Code Feasibility Review
               (engine mechanism map + skill coverage + spikes + verdict)
               and owns docs/architecture/tech-route.md
               → no GDD reaches /design-review without a feasibility verdict
                    |
ARCHITECTURE   /architecture-decision → ADR (technical-director + lead-programmer)
               TD owns strategy; lead owns "can we actually code this"
               UE candidate rule; HIGH-risk APIs source-verified BEFORE Accepted
                    |
PLANNING       /dev-story Phase 3.5 → Implementation Plan (lead-programmer, Opus)
               production/epics/[slug]/[story-id].plan.md
               files + contracts + Build.cs deps + GAS surface
               + API verification list + skill references + test plan + scope guard
               §5 gap → /skill-hunt resolve (查询不落盘) → 候选写进 plan
                    |
               ═══ ONE APPROVAL (ask_user_question) ═══   ← the only approval gate
               (计划 + skill 吸收同一轮决定；approval 记入 run journal)
                    |
DISPATCH       lead-programmer routes to the senior tier (下发)
               independent stories dispatched in parallel
                    |
IMPLEMENT      senior programmer (gameplay/engine/ai/network/ui/tools)
               integrates the domain's skill references, writes code + tests
               autonomous within plan scope — no per-file asks
               verify-before-write: unverified engine API ⇒ read the real header
                    |
VERIFY         /ue-build — UBT compile (<EDITOR_TARGET> Win64 Development)
               4 道代码化质量门：compile=0错 / tests=100% / api-verified=0 PENDING
                                 / scope=0越界   —— iteration 上限 3，用完即终态
               engine-API errors → /learn-engine-api fix
                    |
CLOSE          report (skills consulted + findings) → lead integration review
               → /code-review → /story-done (re-checks the build gate)
               findings feed tech-route status + engine-reference snapshots

  ↳ 全程：每个阶段进出 / 审批 / 过门 追加一行到
    production/runs/[story-id].run.jsonl（只追加，不重写）
    阶段转移必须对照 run-journal.md §2 的阶段图 —— 不凭记忆推进
```

## Stylized Render Pipeline Flow (style-lock → architecture ∥ pipeline)

```
1. game-designer      -- Style-lock gate: consolidates target style into the GDD
                         visual spec (coordinates art-director / creative-director),
                         emits STYLE LOCKED handoff
   ┌── parallel after style-lock ──┐
2a. lead-programmer   -- Plans architecture (+ technical-director ADR); plan §3
                         names the render inputs code exposes (stencil / custom
                         GBuffer / material params / per-Actor tags)
2b. technical-artist  -- Plans the stylized pipeline up the ladder material → SVE
                         → RDG → engine shading and dispatches each rung to its
                         render sub-specialist (materials / render-plugin /
                         render-pipeline / niagara / pcg); full engine-source
                         authority at the top rung (ADR + Lumen/VSM/RT check)
   └───────────────────────────────┘
3. technical-artist   -- Interface align with lead-programmer (declares missing
                         render inputs); infeasible style points go back to
                         game-designer for a trade-off (closes the loop)
4. /ue-build          -- Compile + acceptance vs Style Bible criteria
```

The two tracks run in parallel after style lock and meet at the interface
alignment in step 3 — a style point the code side cannot feed is handed back to
`game-designer` as a trade-off, never silently reinterpreted.

## Two Approval Modes

| Artifact | Mode |
|---|---|
| Design docs (GDD, ADR, UX, production docs) | Per-write approval — unchanged: "May I write this to [path]?" |
| Code stories (source + tests) | **Plan-approval** — one approval on the Implementation Plan, then autonomous implement + verify |

Always still user-gated: out-of-plan files, plan amendments, design-doc edits,
INFEASIBLE overrules, commits/pushes.

## Roles

| Agent | Tier | Model | Owns |
|---|---|---|---|
| `technical-director` | Architecture | opus | ADR strategy, UE-native option sourcing, risk gates |
| `lead-programmer` | Code chief (统筹) | opus | Inception feasibility verdicts, Tech Route, Implementation Plans, dispatch, integration & code review |
| `gameplay/engine/ai/network/ui/tools-programmer` | **Senior programmers** | sonnet | Writing the code: skill-integrated, plan-scoped, build-verified |
| `unreal-specialist` (+ `ue-gas/blueprint/replication/umg/animation-specialist`) | Verification | sonnet | Source Verification Protocol — headers are evidence |
| `game-designer` / `systems-designer` | Design (code-aware) | sonnet | Specs in implementable terms; GDDs carry a `Code-Feasibility:` verdict before review |
| `technical-artist` | Rendering / stylization | opus | Leads the render pipeline: decides the ladder rung, plans it and dispatches implementation to its sub-specialists up the ladder material → SVE → RDG → engine shading; holds **full authority to modify engine shading source** when plugin-level can't express the style (records an ADR + Lumen/VSM/RT compatibility check, runs `/ue-build`) |
| `ue-materials/render-plugin/render-pipeline/niagara/pcg-specialist` | **Render sub-specialists** (under `technical-artist`) | sonnet | Implement their domain inside the TA's plan — materials and toon shading (rung 2), SVE and RDG plugin passes (rungs 3–4), engine shading by ADR plus GI/VSM/MegaLights (rung 5), Niagara VFX, PCG; own those knowledge skills; hand a rung they cannot express back to `technical-artist` |
| `ue-asset-pipeline/pipeline-plugin-specialist` | **Pipeline sub-specialists** (under `technical-director`) | sonnet | Implement inside the plan: the asset pipeline (scripted import, migration by dependency closure, redirectors, cook steps, offline `.uasset` reading) and the module/plugin structure (Build.cs, link/UHT errors, CoreRedirects, third-party libraries as plugins); own those knowledge skills; never adopt a tool, plugin or library — that is `technical-director`'s sign-off |

## Lyra baseline (Lyra 基座)

**The code architecture is always Lyra, then Lyra + GAS.** Every project starts on
Lyra's architecture (`/setup-engine` § 7.5 creates it that way); GAS is the second
layer, used the way Lyra uses it. This is a studio constant, not a project default:
there is no opt-out. An ADR chooses a *technique inside* the Lyra architecture
(CMC or Mover, Motion Matching or linked anim layers, a render feature) — never a
different architecture. A plan that builds outside it is returned at plan approval.

**Scope.** The baseline governs game projects and the code stories built in them. It does
not govern reconstruction tooling: `/als-reconstruct` (`als-reconstruction-engineer`,
`<STUDIO>/tools/als-reconstruction/`) rebuilds an existing plugin — ALS-Refactored — in a project of
its own, from a recipe spec, and verifies it against the original. Its target and reference
projects are measurement subjects, not studio games; nothing in them is a Lyra or code-pipeline
artifact, and nothing from them enters a game project except through a story that follows this
pipeline.

| Layer | What it is | Skills (map marker) |
|---|---|---|
| **1 — Lyra** | Experiences + PawnData, modular gameplay actors, the `PawnExtension` / `HeroComponent` init-state chain, GameFeature plugins and actions, tag-routed input, CommonUI layers + UIExtension, GameplayMessage channels, CommonUser | ★ `ue-lyra-*`, `ue-game-features`, `ue-common-user-online` |
| **2 — Lyra + GAS** | GAS the Lyra way: ASC on the PlayerState, ability sets granted by PawnData / Experience actions, activation policy and group, tag relationship mapping, input tags routed to the ASC | ☆ `ue-gameplay-abilities` |
| Underneath | Engine layers the Lyra pattern is built from — read for mechanics, never as a replacement | `ue-gameplay-framework`, `ue-input-system`, `ue-ui-umg-slate`, `ue-umg-ui`, `ue-actor-component-architecture` |
| Reference only | Non-Lyra, non-GAS designs — read to port one technique into layer 1/2 | ⊘ `ue-action-system`, `ue-cpp-shooter-framework` |

A story's selected skills follow the layers: the ★ skill takes the first of the
≤ 3 slots, a ☆ skill follows it.

| When the story writes… | Built on | Read first |
|---|---|---|
| A pawn / character / controller / player state | Modular gameplay actors; `PawnExtensionComponent` + `HeroComponent` init-state chain; `PawnData` asset; ASC on the PlayerState | `ue-lyra-experiences` |
| A game mode, playlist or map rule set | An Experience definition + GameFeature actions; rules as GameState components — not a GameMode subclass per mode | `ue-lyra-experiences`, `ue-game-features` |
| An ability, effect or attribute | Layer 2 on layer 1: the ability set granted through PawnData / an Experience action, then GAS the Lyra way | `ue-lyra-experiences`, `ue-gameplay-abilities` |
| Input for gameplay actions | Input config (InputAction → InputTag) routed to the ASC — no direct `BindAction` for abilities | `ue-lyra-input` |
| A screen, menu or HUD element | `CommonActivatableWidget` pushed to a `PrimaryGameLayout` layer; HUD pieces through UIExtension points; world markers through the indicator system — no `AddToViewport` | `ue-lyra-ui` |
| Items, equipment, weapons, ammo | Item definition + fragments; inventory/quick bar on the Controller, equipment on the Pawn; weapon firing as GAS abilities | `ue-lyra-inventory-equipment` |
| Interactables and pickups | `IInteractableTarget` + the interaction ability | `ue-lyra-interaction` |
| Login, sessions, hosting | CommonUser / CommonSession subsystems | `ue-common-user-online` |
| Cross-system events | GameplayMessageSubsystem channels keyed by GameplayTags, not hard references | `ue-lyra-experiences`, `ue-lyra-ui` |
| A new feature or mode as a whole | A GameFeature plugin that adds its components, abilities, input and UI through actions | `ue-game-features`, `ue-lyra-experiences` |

**Where the game code goes.** A project started from the Lyra Starter Game keeps
`LyraGame` as the upstream layer: game code goes in the project's own runtime module
or in GameFeature plugins, and extends Lyra by subclassing, data assets and actions
rather than editing `LyraGame` (a needed edit is kept small and marked, so a Lyra
update can be merged). A project started blank has the Lyra architecture **written
into it at creation** by `/lyra-bootstrap`. It writes the framework plugins Lyra is
built on, the core in the project's module under its prefix, and then GAS the Lyra
way. The skills teach Lyra's class names; the plan uses the project's names from the
class map, `docs/architecture/lyra-baseline.md`. The code root rule for both routes:
`<STUDIO>/docs/code-root-resolution.md` § Lyra projects.

Some pieces are engine plugins (GameplayAbilities, GameFeatures, ModularGameplay,
CommonUI, EnhancedInput). The others are Lyra's 11 framework plugins
(ModularGameplayActors, GameplayMessageRouter, AsyncMixin, GameSubtitles,
PocketWorlds, CommonUser, CommonGame, UIExtension, CommonLoadingScreen,
CommonStartupLoadingScreen, GameSettings): route A has them from the sample, and
route B has all 11 written by `/lyra-bootstrap` from the studio template. Pieces the
bootstrap leaves to stories (teams, cameras, inventory, interaction, settings
screens, online sessions) are written by the story that first needs them, on the
same pattern. The plan's §4 verifies what is present before relying on it.

**Where Lyra comes from.** The code is the studio template
(`<STUDIO>/skills/lyra-bootstrap/templates/`), so no project needs a download.
Epic's Lyra for the pinned version (`<ENGINE>/Samples/Games/Lyra` in a source
checkout) is the *reference*: read to port across versions and to resolve the
`Source/LyraGame/...` paths the ★ skills cite, never copied.
`<STUDIO>/docs/lyra-source-resolution.md` has the ladder and the version-gap rules.

**Techniques chosen inside the architecture:** movement (per the movement ADR — CMC
or Mover, on the Lyra pawn), animation (Lyra's linked anim layers or the GASP /
Motion Matching skills), rendering. `/studio-doctor routing` checks that every
loading-table row offering a ★, ☆ or ⊘ skill lists a ★ skill first.

## Domain → Skill Loading Table (canonical)

Seniors read the matching references BEFORE writing; leads cite them in plan §5.
Reports include `Skills consulted`.

This table is the **floor**, not the ceiling. The studio runs in auto-invoke mode
(`ue-skill-map.md` § How a knowledge skill reaches the work): every agent carries
the `Skill` tool, so a senior that meets a domain the plan did not list loads that
skill itself and names it under `Skills consulted`. The plan's §5 still records
what the lead selected up front.

| Domain | Read first (`<STUDIO>/skills/`) |
|---|---|
| C++ fundamentals, UPROPERTY/GC, containers | `ue-cpp-foundations` |
| Actor/Component design, lifecycle, spawning | `ue-actor-component-architecture`, `ue-spawning-gamemode` |
| Gameplay framework — GameMode, GameState, PlayerController, PlayerState, Pawn | `ue-lyra-experiences` (Lyra layer), `ue-gameplay-framework` (underneath) |
| Modular gameplay — experiences, PawnData, GameFeature actions, init states | `ue-lyra-experiences`, `ue-game-features` |
| Whole-project system composition (architecture work) | `ue-lyra-experiences` (Lyra baseline), `ue-gameplay-abilities` (Lyra + GAS), `ue-rpg-fullstack-architecture` (RPG systems on that baseline) |
| GAS: abilities, effects, attributes, tags | `ue-lyra-experiences` (ability sets via PawnData / Experiences), `ue-gameplay-abilities` (Lyra + GAS); `ue-action-system` reference only |
| Movement — CMC or Mover, per the project's movement ADR | the movement ADR + the `<STUDIO>/engine-reference/unreal/modules/` snapshot, `ue-character-movement` (CMC), `ue-gasp-mover-pipeline` (Mover) |
| Animation, montages, notifies, Motion Matching | `ue-animation-system`, `ue-gasp-cpp-performance`, `ue-gasp-overlay-layering`, `ue-gasp-multiplayer-replication` |
| ALS native Blueprint architecture, curves, state machines, and action extensions | `ue-als-blueprint-architecture`, `ue-anim-capability-extension`, `ue-animation-system` |
| ALS-GASP hybrid linked layers and weapon overlays | `ue-als-gasp-hybrid-architecture`, `ue-gasp-overlay-layering`, `ue-animation-system` |
| Cross-species rig morphology and semantic slots | `ue-anim-morphology-generalization`, `ue-animation-system` |
| Motion Matching / GASP locomotion — data, AnimGraph, warping, transitions | `ue-gasp-motion-matching-data`, `ue-gasp-animgraph-warping`, `ue-gasp-data-contracts`, `ue-animation-transition-math` (build order: `ue-gasp-rebuild`) |
| **迁入/清点 GASP 动画资产（依赖闭包、包路径纪律、无头验收）** | `ue-gasp-asset-migration`（施工顺序见 `ue-gasp-rebuild`） |
| Input | `ue-lyra-input` (Lyra layer), `ue-input-system` (underneath) |
| Interaction, inventory, equipment, weapons | `ue-lyra-interaction`, `ue-lyra-inventory-equipment` (Lyra layer); `ue-cpp-shooter-framework` reference only (weapon-feel math to port) |
| UI / UMG / CommonUI | `ue-lyra-ui` (Lyra layer), `ue-ui-umg-slate`, `ue-umg-ui` (widget techniques underneath the CommonUI layers) |
| AI, navigation, State Trees, combat AI | `ue-ai-navigation`, `ue-state-trees`, `ue-ai-combat-behavior` |
| Replication / netcode | `ue-network-replication`, `ue-networking-replication` |
| Online services — login, privileges, sessions, EOS/Steam | `ue-common-user-online` (Lyra CommonUser) |
| **HTTP / REST / JSON / SSE 流式 / 文件上传（对外服务，非游戏内同步）** | `ue-http-json` |
| **WebSocket / 长连接 / 裸 TCP socket / 自定义协议 / 心跳重连** | `ue-websocket-tcp` |
| Modules / Build.cs / plugins | `ue-game-features` (Lyra layer — a new feature ships as a GameFeature plugin), `ue-module-build-system` (underneath) |
| Custom Blueprint nodes / Lua scripting layer | `ue-k2node-custom-nodes`, `ue-unlua` |
| **第三方原生库接入（.lib/.dll/SDK）、External module、打包丢 DLL** | `ue-thirdparty-library` |
| Data assets / tables / config | `ue-data-assets-tables` |
| Save / serialization | `ue-save-game-system`, `ue-serialization-savegames` |
| VFX / Niagara / materials | `ue-niagara-effects`, `ue-materials-rendering` |
| **音频 / 音效 / 音乐 / 空间化 attenuation / submix 路由 / concurrency / MetaSound** | `ue-audio-system`（⚠️ MetaSound 部分见下方注） |
| **Stylized render pipeline / NPR / toon / 三渲二 / custom ShadingModel / engine shading source** | `ue-stylized-render-pipeline`, `ue-toon-character-shading`, `ue-engine-shader-modification` (owners: `ue-render-pipeline-specialist`; toon craft `ue-materials-specialist` — dispatched by `technical-artist`) |
| **Lighting and shadows — MegaLights, Virtual Shadow Maps, GI strategy** | `ue-megalights`, `ue-virtual-shadow-maps`, `ue-realtime-gi-landscape` (owner: `ue-render-pipeline-specialist`, under `technical-artist`) |
| **GPU-driven rendering — indirect draw, GPU culling, bindless** | `ue-gpu-driven-rendering` (owner: `ue-render-plugin-specialist`, under `technical-artist`) |
| **Custom render pass / screen-space (outline, SSAO/SSR/SSGI) / post-process in C++ / read G-buffer** | `ue-scene-view-extension` (owner: `ue-render-plugin-specialist`, under `technical-artist`) |
| **Compute shaders / RDG / GPGPU / GPU readback / Niagara compute** | `ue-rdg-compute-shaders`, `ue-niagara-compute-integration` |
| **Procedural runtime geometry / terrain-adaptive traversal / procedural generation** | `ue-procedural-terrain-animation`, `ue-procedural-generation` |
| **Gaussian splatting / novel renderers** | `ue-gaussian-splatting-renderer` |
| Async / threading | `ue-async-threading` |
| Scratch allocation in hot paths | `ue-memory-stack` |
| Mass Entity / crowds | `ue-mass-entity` |
| World Partition, level streaming, travel | `ue-world-level-streaming` |
| Cinematics / Sequencer / Movie Render Queue | `ue-sequencer-cinematics` |
| **多步异步流程编排（加载/登录/初始化管线，避免回调嵌套）** | `ue-controlflows` |
| **独立桌面程序 / Program target / 自写 Slate 主循环**（编辑器内工具仍走 `ue-editor-tools`） | `ue-slate-standalone-program` |
| Physics / collision / projectiles | `ue-physics-collision`, `ue-projectiles` |
| Editor tooling | `ue-editor-tools`, `ue5-mcp`, `ue-toolset-authoring`; reading `.uasset` without the editor: `ue-uasset-forensics` |
| Testing / debugging | `ue-testing-debugging` |
| Performance | `ue-performance-optimization`, `ue-gasp-cpp-performance`; tile-based / shader cost: `ue-mobile-tbdr-perf` |

**Not in this table by design:** `ue-build` (it *is* the VERIFY gate, not domain reading),
`ue-project-context` (writes the context file the others read), `ue-mcp-skill-sync`
(skill-library maintenance), and every `engine: UNVERIFIED` skill (today:
`ue-anti-cheat-surface`, reached through `/security-audit`, and `ue-gameplay-cameras`,
whose engine parts a Lyra camera mode is built from — read it with `ue-lyra-experiences`). Ownership for all of
them: `<STUDIO>/docs/ue-skill-map.md`.

Domain not covered here → flag it (skill-library gap) in the plan and the
feasibility review; that's a learning cost the lead must see, not a silent risk.
**并且跑一次 `/skill-hunt <domain>`**（resolve 模式，只查不落盘），把外部候选一行写进
plan §5 —— 缺口带着候选到达，而不是一个光秃秃的 flag。吸收在同一轮 plan 审批里定。

> 吸收进来的外部 skill **未对锁定引擎版本（`<STUDIO>/engine-reference/unreal/VERSION.md`）核实前不进本表**。本表是 senior 写代码前的必读清单，
> 放未核实内容进去 = 把上游 ≤5.3 的 API 当契约。核实通道：`/learn-engine-api`。

**⚠️ `ue-audio-system` 的 MetaSound 部分未对 5.8 核实**（2026-08-09 加入本表时的状态）。
该 skill 是旧版英文 skill，frontmatter 无 `engine:` 标注；而 `VERSION.md` 记录 5.8 **确认变更**
了 MetaSound API —— `FNodeClassMetadata::DefaultInterface` 参数由 `FVertexInterface` 改为
`FClassInterface`（`FClassInterface` 已出实验阶段），`IDataTypeRegistry` 移除了废弃的
输入/输出节点 helper。skill 正文 §MetaSounds（`UMetaSoundSource`、`MetasoundEngine` 模块依赖）
成文于此变更之前。

- **UAudioComponent / SoundCue / attenuation / submix / concurrency 部分照常用** —— 未见 5.8 变更
- **动 MetaSound 之前先跑 `/learn-engine-api`** 对引擎头文件核实，再回写该 skill
- 项目当前 `Source/` 内 MetaSound 引用数 = **0**，所以这是潜在坑不是现行阻塞

## Source-of-Truth Chain

1. Engine truth: headers under the engine root
   (`<STUDIO>/engine-reference/unreal/engine-path.local`) — cached in
   `<STUDIO>/engine-reference/unreal/modules/*.md`
2. Feasibility truth: `docs/architecture/feasibility/*.md` +
   `docs/architecture/tech-route.md`
3. Requirement truth: TR-IDs in `docs/architecture/tr-registry.yaml`
4. Decision truth: Accepted ADRs in `docs/architecture/`
5. Layer rules: `docs/architecture/control-manifest.md`
6. Conventions & build config: `<STUDIO>/docs/technical-preferences.md`

## Premise Tiers — 前提分层

The chain above says **what outranks what**. This says **what to do when a premise is in
none of those files.** Most plan defects are not wrong reasoning over stated facts; they
are unstated assumptions promoted silently into premises.
上表定「谁压过谁」；本节定「当一个前提不在上述任何文件里时怎么办」——
多数计划缺陷不是推理错，是**未言明的假设被悄悄升格成了前提**。

Label every premise a plan, feasibility review, or ADR rests on:

| Tier | Means | Action |
|---|---|---|
| **ESTABLISHED** | Backed by the Source-of-Truth Chain — a header read, an Accepted ADR, a TR-ID, a green build | Use as a premise. Do not re-litigate. |
| **WORKING** | A reasonable inference from code or convention, not directly verified | Use, but **state it in the plan**. If anything later contradicts it, stop and re-derive — do not patch around it. |
| **OPEN** | Unvalidated. No artifact supports it | **Ask before building on it.** An OPEN premise under a HIGH-risk decision is a blocker, not a footnote. |

Tiers move **up only on evidence** — a header read, a compile, a user decision recorded in
a file. They never rise because the plan needs them to.
分层**只能凭证据上移**，绝不因为"计划需要它成立"而上移。

**Anything engine-API-shaped starts at OPEN.** That is the same verify-before-write rule
stated as a default, not a reminder: memory and web docs predate the pinned engine until a header says
otherwise.

**Keep the layers apart** — `observation → finding → attribution → decision`.
A failing test is an *observation*. "The Mover integration is broken" is an *attribution*,
and usually the wrong one on first guess — exclude your own recent edit, a stale build, and
a test-harness fault before blaming a subsystem. Never turn missing evidence into a clean
result: "not observed" ≠ "not present".
**四层不合并**：观察 → 发现 → 归因 → 决策。测试红是「观察」；「Mover 集成坏了」是「归因」，
且初次多半是错的。**缺证据不等于没问题。**

> Adapted from `Jeffallan/claude-skills` `common-ground` (assumption tiers) and
> `gmh5225/awesome-game-security` `research-rigor` (evidence layering), both MIT,
> reviewed 2026-08-09.

## Invariants

- No GDD reaches `/design-review` without a lead-programmer feasibility verdict —
  design that can't be built isn't design (策划必须知道代码)
- No engine API is written from memory — verify-before-write (header read),
  findings recorded so verification is paid once
- No HIGH-risk ADR reaches Accepted without source verification evidence
- Seniors integrate the skill library before writing — `Skills consulted` is a
  required report field
- Every plan premise carries a tier; **OPEN premises are asked, not assumed** —
  an unstated assumption is the defect, not the wrong answer it produces
- No code story closes without a green compile and its planned tests
  (or a capped, documented failure analysis)
- Plans, feasibility reviews, and the tech route are files, not conversation —
  they survive compaction and crashes
- Error-fix iteration cap: 3 — then stop, analyze, report; never thrash
- **强制停**：阶段推进不凭记忆 —— 每次转移对照 `run-journal.md` §2 阶段图；
  非法转移（无审批就 DISPATCH、跳过 VERIFY、红门 CLOSE）一律停下来暴露
- **门是判据不是嘱咐**：compile / tests / api-verified / scope 四门可计算、有阈值、
  有固定的未过动作（`run-journal.md` §3）；二值的门不做成打分门
- **事实只追加**：`production/runs/*.run.jsonl` 记"发生了什么"（审批、过门、blocked），
  `session-state/active.md` 记"现在在哪"。续跑读前者 —— 已批的不再问，已过的门不重跑
- 外部 skill 未经锁定版本源码核实，不进 Domain→Skill Loading Table
