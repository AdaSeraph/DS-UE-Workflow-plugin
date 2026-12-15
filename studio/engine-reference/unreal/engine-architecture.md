# Unreal Engine runtime and editor architecture / 引擎与编辑器架构

> **Provenance.** Written for this template 2026-11-02. Organised after `islamhaqq/UnrealEngineDeepDive`
> @ `2d3da4d` (2024-02-22; Gregory's *Game Engine Architecture* layers mapped onto UE source — **no license
> file**, so nothing is copied; facts restated and several **corrected**, §7), cross-checked with the local
> references and the engine paths that `tumourlove/monolith` 0.24 compiles against. Record:
> `<STUDIO>/engine-reference/unreal/ue-knowledge-distillation-merge.md`.
>
> **Version — names checked against UE 5.8.4.** Every engine file, function, enum value and class named in §2–§4
> was looked up in `AdaSeraph/UnrealEngine5.8` @ `f45729c` (release, `Build.version` 5.8.4) on 2026-11-02 and
> exists there: the four platform launch files, `GuardedMain` / `EnginePreInit` / `EngineInit` / `EditorInit` /
> `EngineTick` / `EngineExit` / `IsEngineExitRequested` (`Launch.cpp`), `PreInitPreStartupScreen` /
> `PreInitPostStartupScreen` (`LaunchEngineLoop.cpp`), the loading phases (`ModuleDescriptor.h`), the tick groups
> (`EngineBaseTypes.h`), the world types (`EngineTypes.h`), `UIpNetDriver` (in the **OnlineSubsystemUtils plugin**,
> hence the config section name), `UDemoNetDriver`, `ReplicationDriverClassName` (`NetDriver.cpp`),
> `CreateReplicationDriverDelegate` (`ReplicationDriver.h`) and UdpMessaging as a Messaging plugin. That is a
> name and location check; the call order in §2 is read from the same files, not traced at run time. For other
> versions see `VERSION.md` § How to read this reference.

## 1. Editor and runtime are one engine / 编辑器与运行时同源

- The editor (`UnrealEditor`) is the engine plus editor modules. Code that only exists in editor builds sits
  behind `WITH_EDITOR` (functions) and `WITH_EDITORONLY_DATA` (members); editor-only modules live under
  `Engine/Source/Editor/` and in plugin modules of type `Editor`. A packaged game is built without them.
- **Which engine object runs** is chosen by config: `UGameEngine` in a game, `UUnrealEdEngine` (an
  `UEditorEngine`) in the editor. Code reaches it through `GEngine`; editor code through `GEditor`
  (null in a game). Test `GIsEditor` for "editor process" and the world type for "is this PIE".
- **Play In Editor is a second world in the same process**, not a separate game: the editor world and each
  PIE world are separate `FWorldContext`s. Statics and singletons are shared between them — a classic PIE bug.

## 2. Start-up and the main loop / 启动与主循环

| Step | Where (engine source) | What it does |
|---|---|---|
| Platform entry | `Runtime/Launch/Private/Windows/LaunchWindows.cpp` (`WinMain`), `Mac/LaunchMac.cpp`, `Linux/LaunchLinux.cpp`, `IOS/LaunchIOS.cpp` | OS entry; calls into `GuardedMain` |
| `GuardedMain` | `Runtime/Launch/Private/Launch.cpp` | `EnginePreInit` → `EngineInit` (or `EditorInit`) → loop → `EngineExit` |
| `FEngineLoop::PreInit` | `LaunchEngineLoop.cpp` | Command line, config (`.ini` hierarchy), core modules, UObject system, then module loading by **loading phase** (`EarliestPossible`, `PostConfigInit`, `PreDefault`, `Default`, `PostDefault`, `PostEngineInit`), which is what a `.uplugin` / `.uproject` `LoadingPhase` selects |
| `FEngineLoop::Init` | same | Creates `GEngine` of the configured class, `GEngine->Init()`, `Start()` — first world, game instance |
| Loop | `Launch.cpp` | `while (!IsEngineExitRequested()) { EngineTick(); }` |
| `FEngineLoop::Tick` | `LaunchEngineLoop.cpp` | Frame begin, input / platform messages, `GEngine->Tick(DeltaSeconds, bIdle)`, Slate tick, render-thread sync, frame end |
| `UEngine::Tick` → `UWorld::Tick` | `Runtime/Engine/Private/` | Per world context: actors and components tick in **tick groups** `TG_PrePhysics` → `TG_StartPhysics` → `TG_DuringPhysics` → `TG_EndPhysics` → `TG_PostPhysics` → `TG_PostUpdateWork` → `TG_LastDemotable`, scheduled by `FTickTaskManager`; timers, latent actions, networking (`NetDriver` tick) |
| Render | render thread (and RHI thread) | The game thread enqueues work (`ENQUEUE_RENDER_COMMAND`); the renderer builds the frame from scene proxies, one frame behind |

Module rule: a module's `StartupModule` runs when it loads (phase above), `ShutdownModule` at unload;
`IMPLEMENT_MODULE(FMyModule, MyModule)` names **your** module class (not `FDefaultModuleImpl`) when it has
start-up logic. `/ue-module-build-system`.

## 3. World, level, actor / 世界层级

```text
UEngine (GEngine)
 └─ FWorldContext[]            WorldType: Game, PIE, Editor, EditorPreview, GamePreview, Inactive
     ├─ UGameInstance          per game/PIE context; outlives level changes; ULocalPlayers; GameInstance subsystems
     └─ UWorld                 (outer: its UPackage, the map)
         ├─ PersistentLevel : ULevel        Actors[] live here
         ├─ StreamingLevels : ULevelStreaming[]  (or World Partition cells / data layers)
         ├─ AGameModeBase      server only
         ├─ AGameStateBase     replicated to all
         ├─ PlayerControllers  one per player (server has all, a client only its own)
         ├─ UNetDriver         when networked
         └─ World subsystems
AActor (outer: its ULevel)
 └─ UActorComponent[]   USceneComponent tree gives transform and attachment; RootComponent
```

- **Outer chain** = ownership for naming and saving: `UPackage` → `UWorld` → `ULevel` → `AActor` → component.
  It is not the attachment hierarchy (scene components) and not the `Owner` used by networking.
- **GC roots**: the world is referenced from the engine's world contexts, actors from their level's
  `Actors` array, components from their actor — so a destroyed actor takes its components with it unless
  something else holds a `UPROPERTY` reference.
- Gameplay classes and their lifetimes: `/ue-gameplay-framework`; Lyra's layering on top:
  `/ue-lyra-experiences`; streaming: `/ue-world-level-streaming`.

## 4. Networking under the replication API / 网络底层

| Layer | Class | Role |
|---|---|---|
| Driver | `UNetDriver` (game: `UIpNetDriver`; demo: `UDemoNetDriver`) | Owns sockets and connections, ticks replication; one per world (plus beacons) |
| Connection | `UNetConnection` (`UIpConnection`) | One per remote peer; packet sequencing, acks, bandwidth, the reliability layer |
| Channels | `UControlChannel`, `UActorChannel` (one per replicated actor per connection), `UVoiceChannel` | Carry **bunches** (reliable or unreliable) inside packets |
| Packet handlers | `PacketHandler` components | Handshake (stateless connect), encryption, compression on raw packets |
| Object identity | `UPackageMap` / `FNetGUIDCache` | Maps objects to `FNetworkGUID`s so references survive the wire |
| Replication driver | legacy per-actor relevancy, **Replication Graph** (`UReplicationGraph`), or **Iris** (production-ready in 5.8 — `VERSION.md`) | Decides what each connection gets each frame |
| Transport | UDP sockets (`ISocketSubsystem`, `FSocket`) | Reliability is UE's own, above UDP |

- Replication Graph is selected by **config**, not by calling a setter in game code:
  `[/Script/OnlineSubsystemUtils.IpNetDriver] ReplicationDriverClassName=/Script/MyGame.MyReplicationGraph`
  in `DefaultEngine.ini` (or `UReplicationDriver::CreateReplicationDriverDelegate()`).
- Prediction in shipped engine code is per system: `UCharacterMovementComponent` (saved moves, server
  correction), GAS prediction keys, the Network Prediction plugin / Mover (`/ue-gasp-mover-pipeline`).
- `UdpMessaging` is **not** game netcode: it is the Message Bus transport for editor/tool communication
  (Unreal Insights session control, multi-user, remote launch).
- API level: `/ue-network-replication` (C++ patterns), `/ue-networking-replication` (concepts).

## 5. Gregory's layers mapped to UE source / 分层对照

| Layer | UE location (Engine/Source …) | Studio skill |
|---|---|---|
| Platform independence (HAL, file, sockets, threads) | `Runtime/Core/Public/HAL/`, `GenericPlatform/`, `Runtime/Sockets/` | `/ue-async-threading` |
| Core systems (containers, math, strings, logging, config, delegates) | `Runtime/Core/` | `/ue-cpp-foundations` |
| Object model, reflection, GC, serialization | `Runtime/CoreUObject/` | `/ue-cpp-foundations`, `/ue-serialization-savegames` |
| Resources (packages, asset registry, streaming) | `Runtime/CoreUObject/` (packages), `Runtime/AssetRegistry/`, `Engine/Classes/Engine/AssetManager.h` | `/ue-data-assets-tables` |
| Low-level renderer (RHI, render core, renderer) | `Runtime/RHI/`, `Runtime/RenderCore/`, `Runtime/Renderer/`, `Runtime/<API>RHI/` | `/ue-rdg-compute-shaders`, `/ue-scene-view-extension` |
| Collision and physics (Chaos) | `Runtime/Experimental/Chaos*`, `Runtime/PhysicsCore/`, `Engine/Classes/PhysicsEngine/` | `/ue-physics-collision` |
| Animation | `Engine/Classes/Animation/`, `Runtime/AnimGraphRuntime/`, plugins (PoseSearch, IKRig, ControlRig) | `/ue-animation-system` |
| Gameplay foundations (UObject/Actor/Component, game framework) | `Runtime/Engine/Classes/GameFramework/`, `Components/` | `/ue-gameplay-framework`, `/ue-actor-component-architecture` |
| Online | `Runtime/Engine/` (net driver), `Plugins/Online/`, `Runtime/Online/` | `/ue-common-user-online` |
| Front end (UI) | `Runtime/Slate*`, `Runtime/UMG/`, CommonUI plugin | `/ue-lyra-ui`, `/ue-ui-umg-slate` |
| Editor | `Editor/UnrealEd/`, `Editor/*`, editor plugin modules | `/ue-editor-tools` |

Module names and key headers per subsystem, with evidence tags: `subsystem-module-header-map.md`.

## 6. Graph editors share one model / 图编辑器同构

Blueprint, material, animation, Niagara, Behavior Tree, State Tree and Sound Cue editors are all
`UEdGraph` + `UEdGraphNode` + `UEdGraphPin` with a per-editor `UEdGraphSchema` deciding which connections
are legal (`TryCreateConnection`). A Blueprint's event graphs are merged into one **ubergraph** function at
compile. Editing any of them from code follows the same cradle — `/ue-editor-tools`
`references/monolith-editor-api-map/README.md`.

## 7. Upstream claims corrected / 原文需要纠正的说法

| Upstream says | Correct statement |
|---|---|
| Netcode lives in `UdpMessaging/…/UdpMessageProcessor.h`; UE's protocol is "UDPG" | Game netcode is `UNetDriver` / `UNetConnection` / channels (§4); UdpMessaging is the Message Bus |
| Enable Replication Graph with `GetNetDriver()->SetReplicationDriver<…>()` in `StartPlay` | Configure `ReplicationDriverClassName` (§4) |
| "Network prediction" example: lerp `SetActorLocation` toward a remote target | That is remote smoothing, not prediction; prediction = local simulation + server reconciliation (CMC, GAS keys, Mover) |
| `IMPLEMENT_MODULE(FDefaultModuleImpl, MyModule)` together with `FMyModule::StartupModule` | The macro must name `FMyModule`, or the start-up code never runs |
| "Assertions are removed in shipping builds" | `check` / `ensure` compile out by default in Shipping; `verify` keeps its expression; `checkf` / `ensureMsgf` follow their base macro |
| `AddToRoot` keeps "the object and all its descendants" | It roots the object; what stays alive is what that object references through reflected properties |
| Class name `UActor` | `AActor` (actors use the `A` prefix) |
