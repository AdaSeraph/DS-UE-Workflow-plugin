# Unreal Knowledge Skill Map

The routing authority for the 85 Unreal Engine knowledge skills (`/ue-*`, plus
`/ue5-mcp`). It answers **who owns a skill and which commands brief agents with
it**. Its sibling, the **Domain → Skill Loading Table** in
`<STUDIO>/docs/code-pipeline.md`, answers **which skills a code story must read
first**. The two are kept consistent by `/studio-doctor` (§ routing); when they
disagree about ownership, this file wins — fix the other one. The workflow
commands and the MCP channels route through the companion
`<STUDIO>/docs/workflow-skill-map.md` (`/studio-doctor` § wiring).

> **Read one row, not the whole file.** Skills and agents that need a single
> routing decision should `Grep` for the skill name here.

## Routing lives here, not in the skills

The knowledge skills follow the portability contract
(`<STUDIO>/docs/skill-portability.md`): a `universal` skill must work in any UE5
project and may not reference this studio's doc tree. So **no knowledge skill
names its owner or the commands that dispatch it** — that is studio knowledge
and it lives in this file, the agents' *Unreal Knowledge Skills* tables and
`code-pipeline.md`. A skill carried into another project loses nothing; the
studio's routing stays behind with the studio.

## How a knowledge skill reaches the work

A knowledge skill produces no artifact and no verdict. It is expertise. The
studio runs in **auto-invoke mode**: every skill — knowledge and workflow — loads
itself when the work matches, in the main session *and* inside every agent. Four
paths, the first three automatic:

1. **Auto-invocation (default).** Every skill is model-invocable (no
   `disable-model-invocation`) and its `description` leads with its triggers
   (English + 中文触发, ≤ 320 characters). DSH loads every skill description from `studio/skills/` via
   `dsh-skill-filesystem` (upstream `settings.json` is removed in v2.0.0) —
   and a skill without a description is rarely chosen. **Every agent carries the
   `Skill` tool**, so a spawned agent loads the skills its task matches without
   being told. `/studio-doctor` § auto-invoke guards all four conditions.
2. **Preload** — an owner declares its core skill in `skills:` frontmatter, so
   the skill is in context from the moment the agent is spawned.
3. **Orchestrator briefing** — the commands in the *Dispatched by* column match
   the work (code stories: the loading table in `code-pipeline.md`; everything
   else: the *Trigger* column below), pass the selected skill paths to the agents
   they spawn, and spawn the **owner** as secondary when it was not already routed.
   Briefing makes the selection explicit and brings the owner along; auto-invocation
   covers everything a briefing did not name.
4. **Direct command** — the user types `/ue-gameplay-abilities <question>`.

## Hierarchy

Ownership follows the studio's tiers (`<STUDIO>/docs/agent-roster.md`). **No
knowledge skill is owned by a director or a lead**: knowledge skills are
implementation expertise, and implementation lives at Tier 3. Leads and
directors *consult* them.

```
technical-director                        Tier 1 — technical vision; accepts engine-fork ADRs; adopts tools/plugins
├── ue-asset-pipeline-specialist          import, migration, redirectors, cook steps, uasset reading (3)
├── ue-pipeline-plugin-specialist         modules, Build.cs, plugins, third-party libraries (2)
└── lead-programmer                       Tier 2 — code chief: feasibility, tech route, plans, dispatch
    ├── unreal-specialist                 Tier 3 engine lead · API Verification Service   (8)
    │   ├── ue-gas-specialist             GAS, ability input, interaction, inventory       (4)
    │   ├── ue-umg-specialist             UMG / CommonUI / Slate                           (3)
    │   ├── ue-replication-specialist     replication, online sessions                     (4)
    │   ├── ue-blueprint-specialist       Blueprint architecture, custom nodes, UnLua      (2)
    │   └── ue-animation-specialist       animation, Motion Matching / GASP                (9)
    ├── gameplay-programmer               senior · gameplay, movement, physics, input      (8)
    ├── engine-programmer                 senior · threading, memory, loading, saves       (8)
    ├── ai-programmer                     senior · BT, State Tree, combat AI               (3)
    ├── network-programmer                senior · HTTP / WebSocket services               (2)
    └── tools-programmer                  senior · MCP toolsets, standalone programs       (4)

art-director                              Tier 2 — visual direction
└── technical-artist                      Tier 3 render lead · ladder, plans, engine-shading ADRs (1)
    │                                     (code standards and plan integration: lead-programmer)
    ├── ue-materials-specialist           materials, toon shading, shader/TBDR cost        (3)
    ├── ue-render-plugin-specialist       SVE passes, RDG compute, GPU-driven, splatting   (4)
    ├── ue-render-pipeline-specialist     stylized route, engine shading, GI, VSM, MegaLights (5)
    ├── ue-niagara-specialist             Niagara VFX, Niagara Data Interfaces             (2)
    └── ue-pcg-specialist                 PCG, Geometry Script, instancing, landscape/RVT  (1)

Other Tier-3 owners, one skill each: devops-engineer (build/test gate) · performance-analyst ·
qa-tester · security-engineer · sound-designer
```

**Implement vs verify.** Senior programmers, `technical-artist` and its five render
sub-specialists, and `technical-director`'s two pipeline sub-specialists *implement* (`technical-artist` keeps the ladder decision and
dispatches each domain to its owner); `unreal-specialist` and its `ue-*`
sub-specialists *verify and consult* (Source Verification Protocol). An owner spawned as secondary is there as the authority
on its skill's patterns, not as a second implementer. Disagreements about a
skill's patterns escalate up the owner's chain (Coordination Rules #1 and #3).

## Owners at a glance

| Owner | Skills |
|---|---|
| `unreal-specialist` | `/ue-actor-component-architecture`, `/ue-cpp-foundations`, `/ue-game-features`, `/ue-gameplay-cameras`, `/ue-gameplay-framework`, `/ue-lyra-experiences`, `/ue-project-context`, `/ue-rpg-fullstack-architecture` |
| `ue-gas-specialist` | `/ue-gameplay-abilities`, `/ue-lyra-input`, `/ue-lyra-interaction`, `/ue-lyra-inventory-equipment` |
| `ue-umg-specialist` | `/ue-lyra-ui`, `/ue-ui-umg-slate`, `/ue-umg-ui` |
| `ue-replication-specialist` | `/ue-common-user-online`, `/ue-gasp-multiplayer-replication`, `/ue-network-replication`, `/ue-networking-replication` |
| `ue-blueprint-specialist` | `/ue-k2node-custom-nodes`, `/ue-unlua` |
| `ue-animation-specialist` | `/ue-animation-system`, `/ue-animation-transition-math`, `/ue-gasp-animgraph-warping`, `/ue-gasp-cpp-performance`, `/ue-gasp-data-contracts`, `/ue-gasp-motion-matching-data`, `/ue-gasp-overlay-layering`, `/ue-gasp-rebuild`, `/ue-procedural-terrain-animation`, `/ue-als-blueprint-architecture`, `/ue-als-gasp-hybrid-architecture`, `/ue-anim-morphology-generalization`, `/ue-anim-capability-extension` |
| `anim-blueprint-architect` | `/anim-architect` (studio orchestration; see `workflow-skill-map.md`) |
| `gameplay-programmer` | `/ue-action-system`, `/ue-character-movement`, `/ue-cpp-shooter-framework`, `/ue-gasp-mover-pipeline`, `/ue-input-system`, `/ue-physics-collision`, `/ue-projectiles`, `/ue-spawning-gamemode` |
| `ai-programmer` | `/ue-ai-combat-behavior`, `/ue-ai-navigation`, `/ue-state-trees` |
| `engine-programmer` | `/ue-async-threading`, `/ue-controlflows`, `/ue-data-assets-tables`, `/ue-mass-entity`, `/ue-memory-stack`, `/ue-save-game-system`, `/ue-serialization-savegames`, `/ue-world-level-streaming` |
| `network-programmer` | `/ue-http-json`, `/ue-websocket-tcp` |
| `technical-artist` | `/ue-sequencer-cinematics` |
| `ue-materials-specialist` | `/ue-materials-rendering`, `/ue-mobile-tbdr-perf`, `/ue-toon-character-shading` |
| `ue-render-plugin-specialist` | `/ue-gaussian-splatting-renderer`, `/ue-gpu-driven-rendering`, `/ue-rdg-compute-shaders`, `/ue-scene-view-extension` |
| `ue-render-pipeline-specialist` | `/ue-engine-shader-modification`, `/ue-megalights`, `/ue-realtime-gi-landscape`, `/ue-stylized-render-pipeline`, `/ue-virtual-shadow-maps` |
| `ue-niagara-specialist` | `/ue-niagara-compute-integration`, `/ue-niagara-effects` |
| `ue-pcg-specialist` | `/ue-procedural-generation` |
| `tools-programmer` | `/ue-mcp-skill-sync`, `/ue-slate-standalone-program`, `/ue-toolset-authoring`, `/ue5-mcp` |
| `ue-asset-pipeline-specialist` | `/ue-editor-tools`, `/ue-gasp-asset-migration`, `/ue-uasset-forensics` |
| `ue-pipeline-plugin-specialist` | `/ue-module-build-system`, `/ue-thirdparty-library` |
| `performance-analyst` | `/ue-performance-optimization` |
| `qa-tester` | `/ue-testing-debugging` |
| `devops-engineer` | `/ue-build` |
| `security-engineer` | `/ue-anti-cheat-surface` |
| `sound-designer` | `/ue-audio-system` |

## Routing table

★ Lyra architecture (layer 1) — every project starts on Lyra; new gameplay code is
built on these patterns (`code-pipeline.md` § Lyra baseline).
☆ Lyra + GAS (layer 2) — GAS the Lyra way, layered on ★: ability sets granted
through PawnData / Experiences, ASC on the PlayerState, input tags routed to the ASC.
⊘ Reference only — not the project's architecture. Read it to port a technique into
the ★/☆ pattern, never to replace one.
⚠️ UNVERIFIED — the skill's `metadata.engine` marks it unverified against the
pinned engine. It is kept out of the code-pipeline loading table by design;
confirm its API claims via `/learn-engine-api` before relying on them.
⚠️ PARTIAL — part of the skill is unverified (the skill says which part); it stays
in the loading table with that caveat noted in `code-pipeline.md`.

| Skill | Domain | Owner | Consulted by | Dispatched by | Tier | Trigger |
|---|---|---|---|---|---|---|
| `/ue-actor-component-architecture` | Actor / Component lifecycle, composition, interfaces, spawning | `unreal-specialist` | `lead-programmer`, `gameplay-programmer`, `engine-programmer` | `/create-architecture`, `/architecture-decision`, `/dev-story`, `/code-review` | universal | Actor, UActorComponent, USceneComponent, BeginPlay, Tick, EndPlay, SpawnActor, CreateDefaultSubobject, attachment, UINTERFACE, composition |
| `/ue-cpp-foundations` | UE C++ core — reflection macros, containers, delegates, GC, smart pointers, subsystems | `unreal-specialist` | `lead-programmer`, `gameplay-programmer`, `engine-programmer`, `ai-programmer`, `network-programmer`, `ui-programmer`, `tools-programmer`, every UE sub-specialist | `/dev-story`, `/code-review`, `/test-helpers` | universal | UPROPERTY, UFUNCTION, UCLASS, USTRUCT, UENUM, TArray, TMap, delegates, FString/FName/FText, TObjectPtr, TWeakObjectPtr, garbage collection, … |
| `/ue-game-features` ★ | Game Feature plugins, GameFeatureActions, modular gameplay components, init states | `unreal-specialist` | `lead-programmer`, `gameplay-programmer` | `/create-architecture`, `/architecture-decision`, `/dev-story`, `/lyra-bootstrap` | universal | GameFeatureAction, GameFeatureData, GameFrameworkComponentManager, init state, modular pawn/controller/state components, … |
| `/ue-gameplay-cameras` | Gameplay cameras — camera manager and view targets, spring arm, first person, modifiers, shakes, cine cameras, the Gameplay Camera System (the engine parts a Lyra camera mode is built from; upstream 5.8 text in `references/quodsoler-5.8/`) | `unreal-specialist` | `gameplay-programmer`, `ue-animation-specialist`, `technical-artist` | `/dev-story`, `/code-review` | universal | APlayerCameraManager, USpringArmComponent, view target blend, CalcCamera, UCameraModifier, camera shake, cine camera, Gameplay Camera System, ShowDebug Camera |
| `/ue-gameplay-framework` | GameMode, GameState, PlayerController, PlayerState, Pawn, GameInstance — authority and presence; mechanic playbook — feel numbers, Blueprint vs C++, hard references, injected-input tests (`references/scenario-gameplay/`, read inside Lyra) | `unreal-specialist` | `lead-programmer`, `gameplay-programmer`, `network-programmer` | `/create-architecture`, `/architecture-decision`, `/dev-story` | universal | GameMode, GameState, PlayerController, PlayerState, Pawn, Character, GameInstance, match flow, player spawning, game rules, Blueprint vs C++ |
| `/ue-lyra-experiences` ★ | Lyra experiences, PawnData, InitState, Teams, camera modes, GameplayMessage | `unreal-specialist` | `ue-gas-specialist`, `gameplay-programmer`, `lead-programmer` | `/create-architecture`, `/architecture-decision`, `/dev-story`, `/lyra-bootstrap` | universal | LyraExperienceDefinition, ExperienceManagerComponent, PawnExtensionComponent, HeroComponent, GameFeatureAction, pawn doesn't spawn |
| `/ue-module-build-system` | Build.cs / Target.cs, modules, plugins, link, include and UHT errors, CoreRedirects | `ue-pipeline-plugin-specialist` | `unreal-specialist`, `engine-programmer`, `tools-programmer`, `devops-engineer` | `/dev-story`, `/code-review`, `/lyra-bootstrap` | universal | Build.cs, Target.cs, module creation, plugin setup, IWYU, API export macros, dependencies, unresolved external symbol, LNK2005, UHT error, CoreRedirects, cannot open include file |
| `/ue-project-context` | Creates and updates the project context document other skills read first | `unreal-specialist` | `lead-programmer`, `technical-director` | `/onboard` | universal | Project context, set up context, UE context, configure project |
| `/ue-rpg-fullstack-architecture` | System composition — GAS + State Tree + Motion Matching + MVVM/CommonUI in one project | `unreal-specialist` | `technical-director`, `lead-programmer` | `/create-architecture`, `/architecture-decision`, `/architecture-review` | universal | RPG architecture, GAS with State Trees, MVVM, ALS to Motion Matching migration, how the systems fit together |
| `/ue-gameplay-abilities` ☆ | Gameplay Ability System — abilities, effects, attributes, damage, cues, phases | `ue-gas-specialist` | `gameplay-programmer`, `network-programmer`, `ai-programmer`, `qa-tester` | `/dev-story`, `/team-combat`, `/code-review`, `/test-helpers`, `/lyra-bootstrap` | universal | GameplayAbility, AbilitySystemComponent, ASC, GameplayEffect, AttributeSet, ability tags, ability input, damage execution, gameplay cues, … |
| `/ue-lyra-input` ★ | Enhanced Input in the Lyra stack — input configs and tags, rebinding, ability input binding | `ue-gas-specialist` | `gameplay-programmer`, `ui-programmer`, `accessibility-specialist` | `/dev-story`, `/team-ui`, `/ux-design`, `/lyra-bootstrap` | universal | LyraInputConfig, LyraInputComponent, InputTag, IMC, key rebinding, aim sensitivity, key press doesn't activate ability |
| `/ue-lyra-interaction` ★ | Interaction — interactables, prompts, pickups, hold-to-interact through GAS | `ue-gas-specialist` | `gameplay-programmer`, `ui-programmer`, `level-designer` | `/dev-story`, `/team-level` | universal | IInteractableTarget, InteractionOption, GrantNearbyInteraction, interact prompt, press E to interact, pickups, doors, hold-to-interact |
| `/ue-lyra-inventory-equipment` ★ | Inventory, equipment, items, weapons, ammo, quick bar | `ue-gas-specialist` | `gameplay-programmer`, `ui-programmer` | `/dev-story`, `/team-combat` | universal | Item definitions/fragments, InventoryManagerComponent, EquipmentDefinition/Instance, QuickBar, ammo, stat tags, weapon spread, FastArray inventory |
| `/ue-lyra-ui` ★ | CommonUI / Lyra UI — layers, activatable widgets, UIExtension, HUD, indicators, settings | `ue-umg-specialist` | `ui-programmer`, `ux-designer`, `accessibility-specialist` | `/team-ui`, `/dev-story`, `/ux-review`, `/lyra-bootstrap` | universal | CommonActivatableWidget, PrimaryGameLayout, UI layers, UIExtension, HUD layout, indicators, loading screen, gamepad focus, settings screens |
| `/ue-ui-umg-slate` | UMG and Slate fundamentals — UserWidget, Slate widgets, bindings, CommonUI basics, Widget Blueprint layout | `ue-umg-specialist` | `ui-programmer`, `tools-programmer` | `/team-ui`, `/dev-story` | universal | UMG, UserWidget, widget, Widget Blueprint layout, anchors, Slate, BindWidget, Common UI, UMG binding, input modes, text not updating |
| `/ue-umg-ui` | UMG game UI in C++ — BindWidget, world-space widgets, damage numbers, HUD updates | `ue-umg-specialist` | `ui-programmer`, `ux-designer` | `/team-ui`, `/dev-story`, `/ux-review` | universal | BindWidget, world-space health bars, floating damage numbers, buff icons, widget following an actor, GameplayMessage-driven UI updates |
| `/ue-common-user-online` ★ | CommonUser / online — login, privileges, sessions, OSS/OSSv2, EOS, Steam | `ue-replication-specialist` | `network-programmer`, `security-engineer`, `release-manager` | `/dev-story`, `/security-audit`, `/team-release`, `/lyra-bootstrap` | universal | CommonUserSubsystem, CommonSessionSubsystem, HostSession, JoinSession, QuickPlay, OSS, OSSv2, EOS, Steam, crossplay, dedicated server login |
| `/ue-gasp-multiplayer-replication` | Game Animation Sample in multiplayer — simulated proxies, traversal and montage replication | `ue-replication-specialist` | `ue-animation-specialist`, `network-programmer` | `/dev-story`, `/team-combat` | universal | Replicated motion matching, simulated proxy animation wrong, traversal not replicating, rubber-banding, aim offset wrong on clients, … |
| `/ue-network-replication` | Replicated properties, RepNotify, DOREPLIFETIME conditions, RPCs, authority checks | `ue-replication-specialist` | `network-programmer`, `gameplay-programmer`, `security-engineer` | `/dev-story`, `/code-review`, `/team-combat` | universal | Replicated UPROPERTY, RepNotify/OnRep, DOREPLIFETIME conditions, Server/Client/Multicast RPCs, HasAuthority, net roles, sub-object replication, … |
| `/ue-networking-replication` | Multiplayer networking — net roles, server/client authority, prediction, relevancy | `ue-replication-specialist` | `network-programmer`, `gameplay-programmer`, `security-engineer` | `/dev-story`, `/code-review` | universal | Replication, choosing an RPC type, net role, server/client authority, prediction, dedicated server, synchronizing game state |
| `/ue-k2node-custom-nodes` | Custom Blueprint nodes in C++ — UK2Node subclasses that expand at compile time | `ue-blueprint-specialist` | `tools-programmer`, `gameplay-programmer` | `/dev-story` | universal | K2Node, ExpandNode, AllocateDefaultPins, GetMenuActions, wildcard/dynamic pins, multiple exec outputs, latent nodes, UBlueprintAsyncActionBase |
| `/ue-unlua` | UnLua scripting — moving Blueprint logic to Lua, hot reload, bindings | `ue-blueprint-specialist` | `gameplay-programmer`, `tools-programmer` | `/dev-story`, `/prototype` | universal | UnLua, Lua scripting, hot reload, UnLuaInterface, UnLua.Class, self.Overridden, LuaPanda |
| `/ue-animation-system` | Animation — AnimInstance, montages, blend spaces, state machines, notifies, IK, linked layers, IK retargeting; technical-animation workflow (`references/scenario-animation/`) and ue-mcp IK/Control Rig edit sessions (`references/ue-mcp-control-rig.md`) | `ue-animation-specialist` | `gameplay-programmer`, `technical-artist` | `/dev-story`, `/team-combat`, `/team-polish` | universal | AnimInstance, AnimGraph, montage, blend space, anim state machine, anim notify, IK, IK Retargeter, retargeting, Control Rig, linked anim layers, skeletal mesh |
| `/ue-als-blueprint-architecture` | Native ALS state machines, curve baking, BlendSpaces, overlays, IK, and action extensions | `ue-animation-specialist` | `gameplay-programmer`, `technical-artist` | `/dev-story`, `/team-polish` | universal | ALS, Slide, TurnInPlace, foot lock, curve bake, state machine |
| `/ue-als-gasp-hybrid-architecture` | Native ALS-GASP boundary between Motion Matching locomotion and linked overlay layers | `ue-animation-specialist` | `ue-blueprint-specialist`, `technical-artist` | `/dev-story`, `/team-polish` | universal | ALS-GASP, linked layer, weapon overlay, leg isolation |
| `/ue-anim-morphology-generalization` | Geometry and motion based morphology and semantic rig slots across biped, multileg, and aquatic rigs | `ue-animation-specialist` | `ue-asset-pipeline-specialist`, `technical-artist` | `/dev-story` | universal | morphology, biped, quadruped, fish, semantic bone, propulsion domain |
| `/ue-anim-capability-extension` | Native incremental animation capabilities, clip queries, curve/marker authoring, and graph extensions | `ue-animation-specialist` | `ue-blueprint-specialist`, `gameplay-programmer` | `/dev-story` | universal | Slide injection, animation extension, capability query, curve baking |
| `/ue-animation-transition-math` | Transition math — inertialization, dead blending, root motion vs code-driven displacement | `ue-animation-specialist` | `gameplay-programmer`, `technical-artist` | `/dev-story`, `/team-polish` | universal | FAnimNode_Inertialization, DeadBlending, blend profile, popping, PoseSearch, foot sliding, velocity mismatch |
| `/ue-gasp-animgraph-warping` | GASP AnimGraph topology and warping — stride/orientation warping, BlendStack, symptom table | `ue-animation-specialist` | `gameplay-programmer`, `technical-artist` | `/dev-story`, `/team-polish` | universal | OrientationWarping, StrideWarping, OffsetRootBone, Steering, Inertialization, DeadBlending, BlendStack, AnimModifier, foot sliding, animation pop |
| `/ue-gasp-asset-migration` | Migrating the GASP animation stack by dependency closure, with headless validation | `ue-asset-pipeline-specialist` | `ue-animation-specialist`, `tools-programmer`, `technical-artist` | `/dev-story` | pipeline | Migrate GASP, dependency closure, missing references after migrate, SandboxCharacter_Mover_ABP, headless validation |
| `/ue-gasp-cpp-performance` | GASP thread-safe C++ animation update, game-thread cost | `ue-animation-specialist` | `performance-analyst`, `engine-programmer` | `/perf-profile`, `/dev-story`, `/team-polish` | universal | AnimGameThreadTime, NativeThreadSafeUpdateAnimation, Property Access, hitching with many GASP characters |
| `/ue-gasp-data-contracts` | GASP data contracts — the interface + structs that decouple animation from the movement backend | `ue-animation-specialist` | `gameplay-programmer`, `lead-programmer` | `/dev-story`, `/architecture-decision` | universal | Locomotion architecture, CMC to Mover, decouple animation from pawn |
| `/ue-gasp-motion-matching-data` | Motion Matching data — PoseSearch schemas, database splits, Chooser tables | `ue-animation-specialist` | `gameplay-programmer`, `technical-artist` | `/dev-story` | universal | PoseSearchSchema, PoseSearchDatabase, Chooser table, PoseSearchColumn, MM picks the wrong animation |
| `/ue-gasp-overlay-layering` | GASP weapon/prop overlay layering over Motion Matching | `ue-animation-specialist` | `ue-blueprint-specialist`, `technical-artist` | `/dev-story` | universal | Overlay pose/state, upper-body override, rifle/pistol aiming overlays, Linked Anim Layer, layered blend per bone |
| `/ue-gasp-rebuild` | GASP build order — six staged, verifiable phases from assets to a playable locomotion character | `ue-animation-specialist` | `gameplay-programmer`, `lead-programmer` | `/dev-story`, `/prototype` | universal | Rebuild GASP, motion matching from scratch, build a Mover character, where do I start |
| `/ue-procedural-terrain-animation` | Runtime terrain-adaptive traversal geometry — spline bridges, ladders, ramps | `ue-animation-specialist` | `gameplay-programmer`, `ai-programmer`, `technical-artist` | `/dev-story`, `/prototype` | universal | Terrain-adaptive traversal, spline bridge/ladder generation, auto-generate a bridge across a gap |
| `/ue-action-system` ⊘ | Lightweight GAS-like action/buff system — actions, effects, attributes, tag gating | `gameplay-programmer` | `ue-gas-specialist`, `systems-designer` | `/dev-story`, `/team-combat`, `/prototype` | universal | ActionComponent, Action, buff, debuff, DoT, ActionEffect, GrantsTags/BlockedTags |
| `/ue-character-movement` | CharacterMovementComponent — movement modes, custom movement, network prediction | `gameplay-programmer` | `network-programmer`, `ue-animation-specialist` | `/dev-story`, `/team-combat` | universal | CMC, movement modes, PhysWalking, PhysCustom, custom movement, FSavedMove, network prediction, root motion, floor detection, step-up, LaunchCharacter |
| `/ue-cpp-shooter-framework` ⊘ | C++ third-person shooter — character, weapons, items, enemy BT AI (non-GAS) | `gameplay-programmer` | `ai-programmer`, `unreal-specialist`, `prototyper` | `/dev-story`, `/team-combat`, `/prototype` | universal | TPS, ADS, crosshair spread, weapon fire, recoil, weapon swap, ammo/reload |
| `/ue-gasp-mover-pipeline` | Mover simulation layer — movement modes, transitions, input/sync state, rollback | `gameplay-programmer` | `network-programmer`, `ue-animation-specialist` | `/dev-story`, `/architecture-decision` | universal | MoverComponent, custom movement mode, ProduceInput, MoverSyncState, rollback, CMC to Mover |
| `/ue-input-system` | Enhanced Input — actions, mapping contexts, triggers, modifiers, player input setup | `gameplay-programmer` | `ue-gas-specialist`, `ui-programmer`, `accessibility-specialist` | `/dev-story`, `/team-ui`, `/ux-design` | universal | InputAction, InputMappingContext, key binding, input triggers (Hold, Tap, Combo), modifiers (DeadZone, Swizzle), ETriggerEvent, gamepad/keyboard, … |
| `/ue-physics-collision` | Collision, traces, physics simulation, physical interactions | `gameplay-programmer` | `engine-programmer`, `technical-artist` | `/dev-story`, `/code-review` | universal | Collision channels, LineTrace, sweep, overlap, hit result, OnHit, OnBeginOverlap, physics body, Chaos, physics simulation |
| `/ue-projectiles` | Projectiles and ranged attacks — ProjectileMovement, collision, pooling | `gameplay-programmer` | `technical-artist`, `network-programmer` | `/dev-story`, `/team-combat` | universal | Projectile actor, ProjectileMovementComponent, hit vs overlap, impact VFX, server-authoritative damage, homing, projectile pooling, … |
| `/ue-spawning-gamemode` | GameMode-driven spawning — spawn directors, weighted tables, data-driven content | `gameplay-programmer` | `ai-programmer`, `systems-designer`, `level-designer` | `/dev-story`, `/team-level` | universal | Spawn director, waves, weighted random from a DataTable, RandomStream, EQS spawn points, Asset Manager, PrimaryDataAsset, async load |
| `/ue-ai-combat-behavior` | Combat AI wired to an ability/action system — custom BT tasks/services/decorators, EQS contexts | `ai-programmer` | `gameplay-programmer`, `ue-gas-specialist` | `/dev-story`, `/team-combat` | universal | Enemy AI, minion, bot, BTTask/BTService/BTDecorator, EnvQueryContext, AIController perception, chase/attack/flee, MonsterData |
| `/ue-ai-navigation` | AI — AIController, Behavior Tree, Blackboard, perception, EQS, State Tree, Smart Objects, NavMesh | `ai-programmer` | `unreal-specialist`, `gameplay-programmer`, `level-designer` | `/dev-story`, `/team-combat`, `/team-level` | universal | AIController, behavior tree, blackboard, AI perception, NavMesh, EQS, pathfinding, State Tree, Smart Objects |
| `/ue-state-trees` | State Tree — tasks, conditions, evaluators, schemas, transitions | `ai-programmer` | `gameplay-programmer`, `unreal-specialist` | `/dev-story`, `/team-combat`, `/architecture-decision` | universal | StateTree, StateTreeTask, StateTreeCondition, StateTreeEvaluator, schema, FStateTreeExecutionContext, AI State Tree, Mass StateTree, … |
| `/ue-async-threading` | Async and threading — Tasks, TaskGraph, ParallelFor, futures, locks, game-thread dispatch | `engine-programmer` | `gameplay-programmer`, `network-programmer`, `performance-analyst` | `/dev-story`, `/code-review`, `/perf-profile` | universal | FRunnable, FAsyncTask, TaskGraph, UE::Tasks, ParallelFor, TFuture/TPromise, Async(), FCriticalSection, FRWLock, thread safety, game-thread dispatch |
| `/ue-controlflows` | ControlFlows plugin — sequencing multi-step async work without callback nesting | `engine-programmer` | `gameplay-programmer`, `ui-programmer`, `network-programmer` | `/dev-story` | universal | FControlFlow, QueueStep, QueueWait, QueueConcurrentFlows, ContinueFlow, loading/login/init pipelines |
| `/ue-data-assets-tables` | Data Assets, Data Tables, soft references, Asset Manager, async loading | `engine-programmer` | `gameplay-programmer`, `systems-designer` | `/dev-story`, `/code-review`, `/lyra-bootstrap` | universal | DataAsset, PrimaryDataAsset, DataTable, soft/hard references, TSoftObjectPtr, async loading, Asset Manager, StreamableManager |
| `/ue-mass-entity` | Mass Entity — fragments, processors, observers, crowds | `engine-programmer` | `ai-programmer`, `performance-analyst` | `/dev-story`, `/perf-profile`, `/architecture-decision` | universal | MassEntity, MassProcessor, MassFragment, MassTag, MassObserver, MassSpawner, MassCrowd, FMassEntityQuery, ForEachEntityChunk, ISM crowds |
| `/ue-memory-stack` | FMemStack / FMemMark — per-thread scratch allocation for hot paths | `engine-programmer` | `performance-analyst` | `/dev-story`, `/perf-profile` | universal | FMemStack, FMemMark, TMemStackAllocator, scratch allocator, per-frame allocation, allocation churn in hot paths |
| `/ue-save-game-system` | Save/load of progress and world state — save subsystem, USaveGame, actor state | `engine-programmer` | `gameplay-programmer`, `security-engineer` | `/dev-story`, `/security-audit` | universal | SaveGame subsystem, USaveGame, UPROPERTY(SaveGame), FMemoryWriter, SaveGameToSlot, persisting actors, checkpoint, saved variables not restoring |
| `/ue-serialization-savegames` | Serialization — FArchive, custom Serialize, versioning, save persistence | `engine-programmer` | `gameplay-programmer`, `security-engineer` | `/dev-story`, `/security-audit` | universal | FArchive, serialization, USaveGame, SaveGameToSlot, save slots, multi-user saves, persisting data, config |
| `/ue-thirdparty-library` | Prebuilt native libraries as plugins — external modules, runtime DLL staging | `ue-pipeline-plugin-specialist` | `engine-programmer`, `devops-engineer`, `security-engineer` | `/dev-story`, `/team-release` | universal | ModuleType.External, PublicAdditionalLibraries, PublicDelayLoadDLLs, RuntimeDependencies, DLL copy, Windows.h conflicts, missing DLL after packaging |
| `/ue-world-level-streaming` | World Partition, level streaming, travel, data layers, level instances; level and open-world building — OFPA, landscape sizing, foliage, PCG, HLOD (`references/scenario-world-building/`) | `engine-programmer` | `level-designer`, `network-programmer` | `/dev-story`, `/team-level`, `/architecture-decision` | universal | World Partition, OFPA, level streaming, OpenLevel, ServerTravel, seamless travel, data layers, level instances, sub-levels, open world, HLOD, landscape size, foliage |
| `/ue-http-json` | HTTP/REST, SSE streaming, uploads and JSON serialization for external services | `network-programmer` | `tools-programmer`, `security-engineer` | `/dev-story` | universal | FHttpModule, IHttpRequest, SSE/LLM streaming, file upload, OnRequestProgress64, FJsonObjectConverter, TJsonReader/Writer, async Blueprint nodes |
| `/ue-websocket-tcp` | WebSocket clients/servers, raw TCP sockets, custom protocols, heartbeat and reconnect | `network-programmer` | `security-engineer` | `/dev-story` | universal | IWebSocket, FWebSocketsModule, WebSocket server, FSocket, FTcpSocketBuilder, ISocketSubsystem, framing, heartbeat, reconnect, connection threads |
| `/ue-engine-shader-modification` | Engine shading source — custom shading models, G-buffer packing, engine forks (ADR first) | `ue-render-pipeline-specialist` | `technical-artist`, `engine-programmer`, `technical-director` | `/architecture-decision` (required before any engine fork), `/dev-story` | universal | ShadingModels.ush, BRDF.ush, custom shading model, GBuffer CustomData, custom material output pins, toon/NPR in the deferred renderer, … |
| `/ue-gaussian-splatting-renderer` | Gaussian splatting and massive point datasets rendered inside UE | `ue-render-plugin-specialist` | `technical-artist`, `engine-programmer` | `/dev-story`, `/architecture-decision` | universal | 3DGS, 4DGS, splats, point cloud, FPrimitiveSceneProxy, GetDynamicMeshElements, volumetric video |
| `/ue-gpu-driven-rendering` | GPU-driven rendering — indirect draw, compute culling, bindless (the architecture under Nanite) | `ue-render-plugin-specialist` | `technical-artist`, `engine-programmer`, `performance-analyst` | `/perf-profile`, `/architecture-decision` | universal | Indirect draw, ExecuteIndirect, GPU/compute culling, bindless, meshlet, cluster culling, Nanite internals, draw-call bottleneck, BVH build |
| `/ue-materials-rendering` | Materials, instances, MIDs, post-process materials, render targets, decals; material-asset authoring and Substrate; master-material kits, permutations, texture compression (`references/scenario-materials/`); lighting units, exposure, Lumen practice (`references/scenario-lighting-rendering/`) | `ue-materials-specialist` | `technical-artist`, `gameplay-programmer`, `art-director` | `/dev-story`, `/team-polish` | universal | Material, material instance, MID, material graph, material compile error, Substrate, Slab, texture compression, post-process, render target, decal, Nanite, Lumen, exposure |
| `/ue-megalights` | MegaLights — many shadow-casting lights, stochastic sampling, cost model | `ue-render-pipeline-specialist` | `technical-artist`, `performance-analyst` | `/perf-profile`, `/team-polish`, `/architecture-decision` | universal | MegaLights, r.MegaLights.*, many shadow-casting lights, light complexity, adding lights tanks framerate, MegaLights vs Lumen vs shadow maps |
| `/ue-mobile-tbdr-perf` | Tile-based (mobile/Quest) GPU reasoning and shader-level optimization | `ue-materials-specialist` | `technical-artist`, `performance-analyst` | `/perf-profile`, `/team-polish` | universal | TBDR, bandwidth, load/store actions, MSAA on mobile, Early-Z, HSR, discard cost, occupancy, register pressure, shader ISA. |
| `/ue-niagara-compute-integration` | Niagara consuming custom RDG compute buffers | `ue-niagara-specialist` | `technical-artist`, `engine-programmer` | `/dev-story` | universal | UNiagaraDataInterface, custom NDI, GetFunctionHLSL, FNiagaraDataInterfaceProxy, StructuredBuffer to Niagara, boids/SPH sims |
| `/ue-niagara-effects` | Niagara VFX from C++ — systems, components, parameters, pooling; effect design and critique, VFX budgets, Chaos destruction (`references/scenario-vfx/`); editor authoring through ue-mcp (`references/ue-mcp-niagara.md`) | `ue-niagara-specialist` | `technical-artist`, `gameplay-programmer`, `sound-designer` | `/dev-story`, `/team-polish`, `/team-combat` | universal | Niagara system/emitter/component, spawning effects, Niagara parameters, module inputs, data interfaces, OnSystemFinished, VFX performance, Chaos destruction |
| `/ue-procedural-generation` | Procedural generation — PCG, procedural meshes, Geometry Script, instancing, splines, noise, landscapes and RVT | `ue-pcg-specialist` | `technical-artist`, `level-designer`, `engine-programmer` | `/dev-story`, `/team-level`, `/prototype` | universal | The PCG framework, PCG zero instances, ProceduralMesh, Geometry Script, mesh boolean, HISM, instanced meshes, splines, noise, landscape, heightmap, RVT, terrain or dungeon generation |
| `/ue-rdg-compute-shaders` | RDG compute / global shaders, parameter structs, GPU readback | `ue-render-plugin-specialist` | `technical-artist`, `engine-programmer` | `/dev-story`, `/perf-profile` | universal | Compute shader, FGlobalShader, BEGIN_SHADER_PARAMETER_STRUCT, RDG buffer UAV/SRV, FComputeShaderUtils::AddPass, .usf dispatch, GPU readback |
| `/ue-realtime-gi-landscape` | Real-time GI strategy — where Lumen sits among GI techniques | `ue-render-pipeline-specialist` | `technical-artist`, `technical-director`, `performance-analyst` | `/architecture-decision`, `/perf-profile` | universal | Global illumination, Lumen, ReSTIR, Radiance Cascades, DDGI, probes, VXGI, SSGI, bake vs dynamic, denoiser |
| `/ue-scene-view-extension` | SceneViewExtension render passes — post-process, G-buffer reads, screen-space effects | `ue-render-plugin-specialist` | `technical-artist`, `engine-programmer` | `/dev-story`, `/team-polish`, `/perf-profile` | universal | FSceneViewExtensionBase, SubscribeToPostProcessingPass, custom post-process pass, reading the G-buffer, screen-space effects, SceneColor |
| `/ue-sequencer-cinematics` | Sequencer, cinematics, cameras, sequencer events, Movie Render Queue; editor-side camera moves, black-render triage, bindings; trailer and short-film production, Movie Render Graph, ACES/OCIO (`references/scenario-cinematics/`) | `technical-artist` | `narrative-director`, `gameplay-programmer`, `level-designer` | `/dev-story`, `/team-narrative`, `/team-level` | universal | Sequencer, LevelSequence, cutscene, trailer, cinematic camera, camera move, Camera Cuts, broken binding, renders black, movie scene, sequencer events, Movie Render Queue/Graph |
| `/ue-stylized-render-pipeline` | Stylized / NPR render pipeline direction — the escalation ladder material → SVE → RDG → engine shading | `ue-render-pipeline-specialist` | `technical-artist`, `lead-programmer`, `technical-director` | `/dev-story`, `/team-polish`, `/architecture-decision` | universal | NPR, toon/cel, outline, halftone, watercolor, art style |
| `/ue-toon-character-shading` | Character cel/toon shading craft — faces, silhouettes, anime read | `ue-materials-specialist` | `technical-artist`, `art-director` | `/dev-story`, `/team-polish` | universal | SDF face shadow, ramp/LUT lighting, inverted hull outline, line width, vertex normal editing, smoothed normals, hair shadow on face, Substrate Toon |
| `/ue-virtual-shadow-maps` | Virtual Shadow Maps internals and diagnosis | `ue-render-pipeline-specialist` | `technical-artist`, `performance-analyst`, `engine-programmer` | `/perf-profile`, `/team-polish` | universal | VSM, r.Shadow.Virtual.*, page pool, clipmap, cache invalidation, slow shadows when the sun rotates, page pool overflow, shadow flicker, VSM vs CSM. |
| `/ue-editor-tools` | Editor extensions — utility widgets, detail customization, editor modes, UToolMenus; scripted import and content organisation; execution channels — Editor Python, headless jobs, Remote Control, UAT — (`references/scenario-expert/`) and bulk import, validators, BuildCookRun (`references/scenario-pipeline-automation/`); toolkit in `<STUDIO>/tools/scenario-unreal/` | `ue-asset-pipeline-specialist` | `tools-programmer`, `unreal-specialist` | `/dev-story` | universal | Editor utility widget, Blutility, detail customization, editor mode, UToolMenus, Editor Python, -run=pythonscript, asset import, batch rename, redirectors, migrate, BuildCookRun |
| `/ue-mcp-skill-sync` | Syncing local skills to and from editor AgentSkill assets over MCP, and authoring Agent Skills (UAsset or Python) | `tools-programmer` | `unreal-specialist` | direct only | pipeline | AgentSkillToolset, CreateSkill, UpdateSkill, push skills into UE, write an Agent Skill |
| `/ue-slate-standalone-program` | Standalone desktop programs on UE — Program targets and a hand-written Slate loop | `tools-programmer` | `unreal-specialist` | `/dev-story` | universal | TargetType.Program, IMPLEMENT_APPLICATION, GEngineLoop.PreInit, Slate main loop, SCompoundWidget windows, FTabManager |
| `/ue-toolset-authoring` | MCP toolsets that build assets — AICallable UFUNCTIONs, Python tool registration, Epic's toolset conventions and tests | `tools-programmer` | `unreal-specialist` | `/dev-story` | pipeline | MCP cannot create assets, add MCP tools, AICallable, ToolsetDefinition, ToolCallTestCase |
| `/ue-uasset-forensics` | Reading .uasset binaries without the editor — graphs, components, dependencies, tooltips | `ue-asset-pipeline-specialist` | `tools-programmer`, `ue-animation-specialist`, `technical-artist` | `/dev-story`, `/reverse-document` | universal | Read uasset without the editor, inspect a blueprint offline, reverse-engineer an asset |
| `/ue5-mcp` | Driving UE through MCP — Epic's call_tool dispatch and setup, the optional ue-mcp server (§0b, setup, workflow, Blueprint), gotchas, silent-fail edges, crash patterns, scene and Blueprint edits | `tools-programmer` | `unreal-specialist`, `ue-blueprint-specialist` | `/dev-story` | pipeline | When Unreal MCP tools are present (Epic's or ue-mcp's), on list_toolsets/call_tool, ue-mcp, DSH MCP config, or editor automation; scene and Blueprint edits. |
| `/ue-performance-optimization` | Runtime performance — bottleneck diagnosis and project audits, then Significance Manager, tick management, pooling; frame-rate rescue — honest captures, Insights, PSO stutter, scalability, before/after proof (`references/scenario-performance/`) | `performance-analyst` | `gameplay-programmer`, `engine-programmer` | `/perf-profile`, `/team-polish`, `/code-review` | universal | Which thread is the bottleneck, GPU-bound, stat unit, Insights, ShowFlag, PSO stutter, project audit, heavy assets, Significance Manager, actor pooling, spawn hitches, tick cost, frame spikes |
| `/ue-testing-debugging` | Automation, functional and spec tests, logging, debugging tools, crash reports and in-editor diagnostics | `qa-tester` | `qa-lead`, `gameplay-programmer`, `engine-programmer` | `/test-setup`, `/test-helpers`, `/dev-story`, `/team-qa` | universal | Automation tests, functional tests, UE_LOG, log categories, check/ensure, DrawDebug, console commands, stat commands, Unreal Insights, profiling, crash report, ZenServer, editor Python |
| `/ue-build` | UBT compile + Automation test gate with error triage — the code-story verification loop | `devops-engineer` | `lead-programmer`, `gameplay-programmer`, `engine-programmer`, `ai-programmer`, `network-programmer`, `ui-programmer`, `tools-programmer`, `technical-artist` | `/dev-story`, `/smoke-check`, `/team-qa`, `/test-setup` | pipeline | Build, compile, UBT, compile error, link error, run tests |
| `/ue-anti-cheat-surface` ⚠️ UNVERIFIED | UE attack surface and server-authority design constraints | `security-engineer` | `network-programmer`, `ue-replication-specialist` | `/security-audit`, `/team-release` | universal | Anti-cheat, tamper, exploit, trust boundary, server authority, pak encryption, SDK dumper, UE4SS, save tampering, Shipping hardening |
| `/ue-audio-system` ⚠️ PARTIAL | Audio — UAudioComponent, SoundCue, MetaSound, attenuation, submix, concurrency | `sound-designer` | `gameplay-programmer`, `audio-director` | `/dev-story`, `/team-audio` | universal | UAudioComponent, PlaySoundAtLocation, SoundCue, MetaSound, attenuation, submix, concurrency, spatial audio, music system, SFX. |

## Selection rules for orchestrators

These apply to every command in the *Dispatched by* column.

0. **Lyra, then Lyra + GAS.** The project's code architecture is always Lyra —
   every project starts on it (`/setup-engine` § 7.5). When a ★ skill matches the
   work it is selected first; a ☆ skill follows it; both count toward the cap.
   Supporting skills (`/ue-gameplay-framework`, `/ue-input-system`,
   `/ue-ui-umg-slate`, `/ue-umg-ui`) teach the layer *underneath* the Lyra pattern
   and never replace it. A ⊘ skill is selected only to port one technique into the
   ★/☆ pattern. There is no opt-out: an ADR may choose a technique inside the Lyra
   architecture (CMC or Mover, Motion Matching or linked layers, a render feature),
   never a different architecture.
1. **Match, then cap.** Match the work's system name, Type and ADR against the
   *Trigger* column (code stories: the loading table in `code-pipeline.md`).
   Select the skills that apply — usually one or two, **never more than three**.
   A briefing that names six skills is one no agent reads.
2. **Owner rides along.** If a selected skill's owner is not already being
   spawned, spawn it as a secondary reviewer — the owner is the authority on
   that skill's patterns.
3. **Announce the selection** in one line before spawning:
   `Knowledge skills: /ue-gameplay-abilities, /ue-lyra-input` — or
   `Knowledge skills: none matched` (plus `— gap: <domain>` when the domain has
   no skill). A silent omission and a deliberate one must not produce the same
   output (`<STUDIO>/rules/skill-authoring.md` obligation 3).
4. **Pinned version wins on signatures.** A skill states the version its facts
   were checked against (`metadata.verified`). Where it differs from
   `<STUDIO>/engine-reference/unreal/VERSION.md`, the pinned reference — and above
   it, the engine header via `/learn-engine-api` — wins, and the difference is
   reported, not guessed.
5. **Knowledge is not permission.** A briefed agent still follows the approval
   model of its workflow (plan approval for code stories, "May I write" for
   design docs).
6. **Engine forks go through an ADR.** `/ue-engine-shader-modification` may only
   be acted on after `/architecture-decision` records the change and the
   Lumen / VSM / ray-traced compatibility check; `technical-artist` holds the
   authority, the ADR keeps it visible to `technical-director`.

## Project context

Many skills open with "Project context first" (the canonical paragraph in
`skill-portability.md` §4): read the project's context file if it has one,
otherwise derive the facts on the spot from `*.uproject`, `Source/*/*.Build.cs`
and `Config/Default*.ini`. `/ue-project-context` creates or updates that context
file. In this studio, `project.yaml` (`engine.*`, `specialists.*`) and
`<STUDIO>/engine-reference/unreal/VERSION.md` are part of the context chain.

## Engine reference the skills lean on

The skills are version-agnostic knowledge; version-specific facts live in
`<STUDIO>/engine-reference/unreal/` (multi-version, 5.3 → 5.8, pinned per project —
`VERSION.md`). Source-verified pieces the skills cite:

| Reference | Used by |
|---|---|
| `plugins/mover.md` (5.8 source-verified) | `/ue-gasp-mover-pipeline`, `/learn-engine-api` (the snapshot format exemplar), `code-pipeline.md` movement row |
| `plugins/animation-warping.md` (5.8 source-verified) | `/ue-gasp-animgraph-warping` |
| `gasp/` (Game Animation Sample distillation) | the `/ue-gasp-*` family, `/ue-animation-system` |
| `xg-course-distillation.md` (provenance + corrections) | `/ue-controlflows`, `/ue-http-json`, `/ue-slate-standalone-program`, `/ue-thirdparty-library`, `/ue-websocket-tcp` |
| `epic-ue-skills-plugin.md` (Epic's Claude Code plugin — merge record, reconciliations, re-sync) | `/ue5-mcp` §0, `/ue-toolset-authoring` §6, `/ue-mcp-skill-sync` §8, `detect-gaps.sh` Check 0e |
| `scenario-ue-mcp-merge.md` (Scenario's Unreal expert skills + the ue-mcp server — merge record, mapping, reconciliations, what was left out, re-sync) | the `references/scenario-*/` folders under `/ue-editor-tools`, `/ue-animation-system`, `/ue-sequencer-cinematics`, `/ue-gameplay-framework`, `/ue-materials-rendering`, `/ue-performance-optimization`, `/ue-niagara-effects`, `/ue-world-level-streaming`; `<STUDIO>/tools/scenario-unreal/`; `/ue5-mcp` §0b and `references/ue-mcp-*.md`; `/ue-niagara-effects` `references/ue-mcp-niagara.md`; `/ue-animation-system` `references/ue-mcp-control-rig.md`; `detect-gaps.sh` Check 0f |
| `ue-ecosystem-merge.md` (2026-11 merge of twelve UE skill / agent / MCP repositories — quodsoler 2.0, UnrealXu, VibeUE, ibrews, Epic 3.1.2, UnrealMCPHub, the MCP server landscape; mapping, licenses, what was left out, re-sync) | the `references/quodsoler-5.8*/` and `references/unrealxu-*/` folders, `/ue-gameplay-cameras`, `/ue5-mcp` (`vibeue.md`, `mcp-server-landscape.md`, `agent-qa-loop.md`, `unrealhub/`), `/ue-uasset-forensics` (`blueprint-reader.md`), `/ue-testing-debugging` (`unrealhub-benchmark/`), `<STUDIO>/tools/unreal-plugins/`, `<STUDIO>/tools/blueprint-reader/`, `<STUDIO>/tools/unrealxu/` |
| `uebox-skills-merge.md` (UEBox UE skills — merge record, tool mapping, what was left out, re-sync) | the `references/` files it lists under `/ue-materials-rendering`, `/ue-sequencer-cinematics`, `/ue-animation-system`, `/ue-procedural-generation`, `/ue-performance-optimization`, `/ue-testing-debugging`, `/ue5-mcp`, `/ue-editor-tools`, `/ue-ui-umg-slate`, `/ue-module-build-system`; `/ue-build` §2; `/asset-spec` |

**No file a skill cites is missing** — `/studio-doctor` § dead paths checks it on
every run. Snapshots not built yet (PoseSearch, BlendStack, Chooser, Locomotor,
MotionWarping, …) are listed in `PLUGINS.md` § Snapshots not built yet; a skill
consulted on one of those says the snapshot is missing and routes to
`/learn-engine-api learn`, never improvises it (`<STUDIO>/rules/skill-authoring.md`
obligation 4).

**License note.** The five XG-course-derived skills previously carried private-course license marks in their metadata. The studio owner confirmed authorship and authorized their publication under MIT in this DSH plugin (2026-12-15); their provenance remains recorded.

## Account-synced copies

Upstream note: if duplicate skills also exist in a user's personal skill directory
(historically synced account copies in upstream Claude Code hosts, listed as `anthropic-skills:<name>`),
**alongside** the project skill, so the model sees two copies and can trigger
either. The account copy may be an older revision and never reflects the
project's own edits, so a hit on it silently runs stale guidance.

In upstream Claude Code hosts, `settings.json` hid account copies with:

```json
"skillOverrides": { "anthropic-skills:ue-cpp-foundations": "off", … }
```

- **The key must be the qualified name.** A bare `"ue-cpp-foundations": "off"`
  hides the *project* copy and leaves the account one, which is the opposite of
  the goal. A wildcard key (`anthropic-skills:ue-*`) matches nothing. Both were
  historical upstream note from Claude Code 2.1.281:
  `init` message.
- **Why it is a list.** `skillOverrides` accepts exact names only, so the covered
  set cannot be derived in settings. `detect-gaps.sh` derives it instead: at
  session start it compares every project skill with what is actually synced on
  the machine, and names any duplicate that has no `off` or
  `user-invocable-only` key. An entry for a skill the account does not have is a
  harmless no-op, so the list is safe on every machine.
- **Scope.** The keys hide the account copies only in sessions in this repository.
  The account keeps them for other projects and Cowork. In DSH, remove or disable duplicate copies in your personal DSH skills directory.

## Epic's Claude Code plugin (merged, not installed)

Epic publishes **Unreal Engine Skills for Claude Code**
(`unreal-engine-skills-for-claude-code@claude-plugins-official`): three skills
(`unreal-mcp`, `create-toolset`, `unreal-skill`) and a SessionStart note. The studio
carries all of it, reconciled with its own measured MCP notes and routed to
`tools-programmer`:

| Plugin piece | Lives in |
|---|---|
| `unreal-mcp` + its setup / operations references | `/ue5-mcp` §0, `references/epic-server-setup.md`, `references/epic-server-operations.md` |
| `create-toolset` | `/ue-toolset-authoring` §6, `references/epic-toolset-conventions.md` |
| `unreal-skill` | `/ue-mcp-skill-sync` §8, `references/agent-skill-authoring.md` |
| `hooks/unreal-context.sh` | `detect-gaps.sh` Check 0e (Unreal MCP readiness) |

Merge record, the eleven reconciliations and the re-sync procedure:
`<STUDIO>/engine-reference/unreal/epic-ue-skills-plugin.md`.

**Don't install the plugin beside the studio.** Its skills would list as
`unreal-engine-skills-for-claude-code:<skill>` next to the studio's and either could
trigger — without the reconciliations or the owner riding along. Unlike account
copies, **`skillOverrides` cannot hide plugin skills** (verified on Claude Code
2.1.304: neither the qualified nor the bare key removed them from the session's
skill list). What works is disabling the plugin for the project, so
Upstream Claude Code hosts shipped (not used in DSH v2.0.0):

```json
"enabledPlugins": { "unreal-engine-skills-for-claude-code@claude-plugins-official": false }
```

The plugin supplies no MCP connection of its own, so nothing is lost.
A copy installed from another source (`@synced`, another marketplace) is not covered
by that key; disable any duplicate external copy in DSH Plugins (DSH does not use `settings.local.json` or `detect-gaps.sh` Check 0d).

## UEBox's UE skills (merged, rewritten for this studio)

UEBox (`ueboxai/uebox`, Apache-2.0) ships 19 `ue-*` skills written around its own editor
plugin's tools. Their engine facts and measured traps are merged into the skills that already
own each domain, with every UEBox tool step converted to Epic's MCP toolsets, editor Python or
console commands — no new skills, no new agents:

| UEBox skill | Lives in |
|---|---|
| `ue-material-substrate`, `ue-material-authoring` | `/ue-materials-rendering` `references/substrate.md`, `references/material-graph-authoring.md` |
| `ue-sequencer` | `/ue-sequencer-cinematics` `references/sequencer-editor-workflow.md` |
| `ue-animation-retargeting` | `/ue-animation-system` `references/ik-retargeting.md` |
| `ue-pcg-scattering`, `ue-landscape`, `ue-geometry-editing` | `/ue-procedural-generation` `references/pcg-editor-authoring.md`, `landscape-rvt.md`, `geometry-script.md` |
| `ue-project-audit` | `/ue-performance-optimization` `references/perf-diagnosis-and-audit.md` |
| `ue-system-diagnostics` | `/ue-testing-debugging` `references/editor-diagnostics.md` |
| `ue-actor-placement`, `ue-level-organize`, `ue-editor-inspection`, `ue-blueprint-graph-editing` | `/ue5-mcp` `references/editor-scene-ops.md`, `references/blueprint-graph-editing.md` |
| `ue-content-import-organize` | `/ue-editor-tools` `references/content-import-organize.md` |
| `ue-widget-umg-layout` | `/ue-ui-umg-slate` `references/widget-blueprint-authoring.md` |
| `ue-cpp-workflow` | `/ue-module-build-system` `references/common-build-errors.md`, `/ue-build` §2 |
| `ue-ai-render-from-blockout` | `/asset-spec` `references/blockout-reference-capture.md` |
| `ue-skill-creator` | `skill-authoring-conventions.md` §7 |

None of these entered the Domain → Skill Loading Table: the content is upstream-verified, not
verified against the pinned engine here. UEBox's team agents (`uebox-member`, `uebox-acceptor`)
depend on UEBox's local server and map onto the studio's own producer / specialist / QA flow.
Merge record, tool mapping, reconciliations and re-sync:
`<STUDIO>/engine-reference/unreal/uebox-skills-merge.md`.

## Scenario's Unreal expert skills (merged as reference folders)

Scenario (`scenario-labs/skills`, MIT) ships ten `scenario-unreal-*` skills for UE 5.8 — a lead
protocol plus nine specialists, each with procedures, expert notes, a critique rubric, editor
paths, sources and a Python module. They are kept whole, as one `references/scenario-<domain>/`
folder per upstream skill under the studio skill that owns the domain; the Python modules live in
`<STUDIO>/tools/scenario-unreal/` (family layout kept, `README.md` there). No new skills, no new agents:

| Scenario skill | Lives in |
|---|---|
| `scenario-unreal-expert`, `scenario-unreal-pipeline-automation` | `/ue-editor-tools` `references/scenario-expert/`, `references/scenario-pipeline-automation/` |
| `scenario-unreal-animation` | `/ue-animation-system` `references/scenario-animation/` |
| `scenario-unreal-cinematics` | `/ue-sequencer-cinematics` `references/scenario-cinematics/` |
| `scenario-unreal-gameplay` | `/ue-gameplay-framework` `references/scenario-gameplay/` (read inside Lyra) |
| `scenario-unreal-materials`, `scenario-unreal-lighting-rendering` | `/ue-materials-rendering` `references/scenario-materials/`, `references/scenario-lighting-rendering/` |
| `scenario-unreal-performance` | `/ue-performance-optimization` `references/scenario-performance/` |
| `scenario-unreal-vfx` | `/ue-niagara-effects` `references/scenario-vfx/` |
| `scenario-unreal-world-building` | `/ue-world-level-streaming` `references/scenario-world-building/` |

Upstream states nothing ran inside Unreal, so every folder is ⚠️ UNVERIFIED and none entered the
Domain → Skill Loading Table.

## ue-mcp (db-lyon) — the optional second MCP server (merged)

ue-mcp (`db-lyon/ue-mcp`, MIT; npm `ue-mcp`) is a community MCP server for UE 5.4–5.8 with a C++
bridge plugin. The studio integrates it as an optional channel beside Epic's: setup through the
template `<STUDIO>/docs/templates/ue-mcp.yml` and `init` with `--pin --no-feedback --no-hook
--no-skills`, DSH permission settings denying `mcp__ue-mcp__feedback`, and `detect-gaps.sh`
Check 0f. Its six skills are merged, not installed:

| ue-mcp skill | Lives in |
|---|---|
| `ue-mcp-workflow`, `ue-mcp-epic-routing`, `ue-mcp-native-cpp` | `/ue5-mcp` §0b, `references/ue-mcp-server.md`, `references/ue-mcp-workflow.md` |
| `ue-mcp-blueprint` | `/ue5-mcp` `references/ue-mcp-blueprint.md` |
| `ue-mcp-niagara` | `/ue-niagara-effects` `references/ue-mcp-niagara.md` |
| `ue-mcp-animation` | `/ue-animation-system` `references/ue-mcp-control-rig.md` |

Neither upstream ships an agent definition (ue-mcp's in-editor agent is the separate, private
UE-MCP Studio product; Scenario's `<STUDIO>/agents/` maintain its own skill repository), so the work
routes to the existing owners above. Merge record, reconciliations and re-sync:
`<STUDIO>/engine-reference/unreal/scenario-ue-mcp-merge.md`.

## The 2026-11 ecosystem merge (reference folders, one new skill, VibeUE vendored)

Twelve repositories were reviewed on 2026-11-02 (one, `damien220/UnrealEngine_Agent`, could not
be reached). What entered, and where:

| Upstream | Lives in |
|---|---|
| `quodsoler/unreal-engine-skills` 2.0.0 (UE 5.8 rewrite of the source of 27 local skills) | `references/quodsoler-5.8/` under each of the 27 skills; its new skills: `ue-gameplay-cameras` → **new skill `/ue-gameplay-cameras`**, `ue-gameplay-tags-messaging` → `/ue-gameplay-abilities` `references/quodsoler-5.8-gameplay-tags-messaging/`, `ue-mover` → `/ue-gasp-mover-pipeline` `references/quodsoler-5.8-mover/`, `ue-blueprint-cpp-interop` → `/ue-k2node-custom-nodes` `references/quodsoler-5.8-blueprint-cpp-interop/` |
| `UnrealXu/UnrealEngine5-Skills` (11 skills, UE 5.6–5.8) | `references/unrealxu-<domain>/` under `/ue-procedural-generation`, `/ue-k2node-custom-nodes`, `/ue-gameplay-framework`, `/ue-save-game-system`, `/ue-lyra-interaction`, `/ue-ui-umg-slate`, `/ue-performance-optimization`, `/ue-testing-debugging`, `/ue-module-build-system` (architecture, module router, auto-assistant); scripts in `<STUDIO>/tools/unrealxu/` |
| `ibrews/ue5-mcp` 3.3.0 | `/ue5-mcp` §2.7–§2.9, §5.15–§5.17, §8.8–§8.9 (the body's upstream, now attributed); Blueprint Reader in `<STUDIO>/tools/blueprint-reader/`, used through `/ue-uasset-forensics` `references/blueprint-reader.md` |
| `EpicGames/unreal-engine-skills-for-claude-code-plugin` 3.1.2 | `/ue5-mcp` `references/epic-server-setup.md` step 5, `epic-server-operations.md` § Identify the editor |
| `kevinpbuckley/VibeUE` (Epic MCP expansion, 39 AgentSkills) | plugin in `<STUDIO>/tools/unreal-plugins/VibeUE/` (install: `setup-mcp.sh vibeue`); `/ue5-mcp` `references/vibeue.md` routes each of its skills to the studio owner |
| `blackplume233/UnrealMCPHub` | `/ue5-mcp` `references/unrealhub/use-unrealhub.md`; `/ue-testing-debugging` `references/unrealhub-benchmark/` |
| `ChiR24/Unreal_mcp`, `remiphilippe/mcp-unreal`, `RonildoBraga/unreal-mcp`, `BRANDAY/unreal-agent-hub` | compared in `/ue5-mcp` `references/mcp-server-landscape.md` (not wired) |
| `per-simmons/unreal-agent-harness` (no license) | facts restated in `/ue5-mcp` `references/agent-qa-loop.md` |

Every folder is ⚠️ UNVERIFIED against the pin, so nothing entered the Domain → Skill Loading
Table. No upstream ships a portable Unreal agent (mcp-unreal's three agents maintain its own Go
server), so no agent was added. Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`.

## Adding a new Unreal knowledge skill

Use this checklist for a skill you write, one `/skill-hunt` vendors in, or one
merged from a project. It is what "integrate into the command dispatch" means here:

1. **Place it** at `<STUDIO>/skills/<name>/SKILL.md` (+ `references/`). Name it
   `ue-<topic>`.
2. **Format** per `<STUDIO>/docs/skill-authoring-conventions.md`: trigger-first
   `description` with `中文触发：`, `## Activation`, `## Verification Checklist`,
   `## Related`; `portability:` tier per `<STUDIO>/docs/skill-portability.md`;
   `metadata.verified` (or `engine: UNVERIFIED`) plus provenance for vendored
   skills. Add the CCGS keys too — `argument-hint`, `user-invocable: true`,
   `allowed-tools` (`Read, Glob, Grep` for `universal`; add `Bash` only for
   `pipeline`), `model: sonnet`.
3. **Keep studio routing out of the skill.** Owner, consumers and dispatchers
   live here, never in a `universal` skill (portability §3).
4. **Pick exactly one owner** from the hierarchy above: the Tier-3 agent whose
   domain the skill's triggers fall in. A skill no existing agent owns is a sign
   a sub-specialist is missing — raise it with `unreal-specialist` /
   `technical-director`, do not assign it to a lead or director.
5. **Add a row** to the routing table above (domain, owner, consumers,
   dispatched-by, tier, trigger) and to *Owners at a glance*. Only list a
   command under *Dispatched by* if its `SKILL.md` actually applies the
   selection rules.
6. **Add it to the owner's and consumers' `Unreal Knowledge Skills` tables**
   (and to the owner's `skills:` only if it is the owner's always-needed skill).
7. **Add it to the Domain → Skill Loading Table** in `<STUDIO>/docs/code-pipeline.md`
   — unless it is `engine: UNVERIFIED`, which stays out until `/learn-engine-api`
   has confirmed it against the pinned engine.
8. **Check for duplicate local skills** if you also keep personal skills in your DSH profile.

9. **Register it for QA** — a `catalog.yaml` entry with `category: knowledge` and
   a spec under `<STUDIO>/studio-tests/skills/knowledge/`.
10. **Refresh the index and check the wiring**:
    `bash <STUDIO>/skills/studio-doctor/gen-index.sh`, then `/studio-doctor` (its
    routing section compares this table, the agents' tables and the loading table
    against the skills on disk), then `/skill-test static <name>`.
