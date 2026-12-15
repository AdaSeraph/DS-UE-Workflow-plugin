---
name: ue-common-user-online
description: 'Lyra architecture (★ layer 1): online login and sessions via CommonUser and Lyra''s session stack. Triggers on CommonUserSubsystem, CommonSessionSubsystem, HostSession, JoinSession, QuickPlay, OSS, OSSv2, EOS, Steam, crossplay, dedicated server login. 中文触发：联机/会话/登录/主机/匹配/EOS/Steam。'
user-invocable: true
metadata:
  argument-hint: '[login, session or online-service question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-common-user-online/SKILL.md
---

> **DSH invocation:** `/ue-common-user-online [login, session or online-service question]`

# CommonUser / Online Session Architecture (Lyra)

> Facts in this skill were verified against the Lyra 5.8 source (file paths cited throughout). Trust them without re-deriving from source; open project files only to confirm project-local customizations or content assets. 本文结论已经过源码核验，无需重复验证。
> **Path base.** `Source/LyraGame/...` and `Plugins/...` paths are relative to the Lyra sample of the project's engine version: `<ENGINE>/Samples/Games/Lyra` in an engine source checkout (Launcher installs do not include it). A project without a `LyraGame` module carries the same classes under its own prefix. 路径相对引擎源码里的 `Samples/Games/Lyra`；没有 LyraGame 模块的项目用本项目前缀的同构类。


Two engine-grade plugins + thin Lyra glue:
- **CommonUser** (`Plugins/CommonUser/`): `UCommonUserSubsystem` (identity/login/privileges) + `UCommonSessionSubsystem` (host/find/join/travel). Both GameInstance subsystems, both dual-coded for OSSv1 and OSSv2.
- **CommonGame** (`Plugins/CommonGame/`): `UCommonGameInstance` wires user/session events to UI dialogs and local-player management.
- Lyra: `ULyraGameInstance` (encryption tokens, settings load), `ULyraUserFacingExperienceDefinition` (playlist tile → host request), `ULyraFrontendStateComponent` (press-start/login control flow).

## Activation / 何时用

- **Mandatory（Lyra 架构，★ 第 1 层）** —— 动任何登录 / 会话 / 主机 / 加入 / 旅行（travel）流程前
- Trigger —— 配置 EOS / Steam / NULL 后端，或改 `DefaultEngine.ini` 的 OSS 段
- Trigger —— 出现「按 Start 进入前厅」「服务器浏览器」「快速匹配」「专用服务器登录」需求
- Trigger —— 需要判断该用 OSSv1(`OnlineSubsystem`) 还是 OSSv2(`OnlineServices`)
- Trigger —— 跨平台联机（crossplay）：Platform 与 Default 上下文分离

**不适用**：
- **复制与 RPC 的写法** → `ue-network-replication` / `ue-gasp-multiplayer-replication`
- **Experience 装配本身** → `ue-lyra-experiences`（本条只管它被会话 URL 触发的那一段）
- **前厅 UI 的控件层级** → `ue-lyra-ui`
- **信任边界 / 反作弊** → `ue-anti-cheat-surface`（本条管「怎么连上」，不管「连上后信谁」）
- 项目若**当前为单机、联机仅在规划中** —— 读本条是为了提前定架构，不是说现在就要接 EOS

## Three online contexts (三套在线上下文)

`ECommonUserOnlineContext`: **Game** (logical "do the right thing" — game code always passes this), **Default** (engine default OSS/Services), **Platform** (console/store OSS, only exists if different from Default). Exists for **crossplay**: a console may have Platform=PSN/Steam for auth/entitlements and Default=EOS as the cross-platform service; login transfers platform auth to the service. In plain NULL/Steam/EOS single-service setups there's no separate platform context and Game≈Default. `HasSeparatePlatformContext()` = "is this crossplay?".

## Key classes

| Class | Location | Role |
|---|---|---|
| `UCommonUserSubsystem` | CommonUser plugin | Login state machine, privileges, controller↔platform-user mapping, trait tags |
| `UCommonUserInfo` | same | Per-local-player identity: per-context net id/nickname/privileges, `InitializationState` |
| `FCommonUserInitializeParams` | same | Input to `TryToInitializeUser`: slot index, input device, privilege, context, guest flags, delegate |
| `UCommonSessionSubsystem` | same | Host/Find/Join/QuickPlay/CleanUp; server+client travel; reservation beacons |
| `UCommonSession_HostSessionRequest` | same | OnlineMode, `MapID` (FPrimaryAssetId), `ExtraArgs` (→ URL options), MaxPlayerCount, lobby/presence flags |
| `UCommonSession_SearchSessionRequest` | same | Search input; `Results` + `OnSearchFinished` |
| `UCommonGameInstance` | CommonGame plugin | Binds all subsystem events; primary-player tracking; error dialogs; invite handling |
| `ULyraUserFacingExperienceDefinition` | `Source/LyraGame/GameModes/` | `CreateHostingRequest()`: MapID + `ExtraArgs["Experience"]=<ExperienceID>` |
| `ULyraFrontendStateComponent` | `Source/LyraGame/UI/Frontend/` | ControlFlow: WaitForUserInit → PressStart → TryJoinRequestedSession → MainScreen |

## Login flow

Entry points → `TryToInitializeUser(Params)`:
- `TryToInitializeForLocalPlay(index, inputDevice, bCanUseGuest)` — privilege `CanPlay`, may create the LocalPlayer. Offline-capable.
- `TryToLoginForOnlinePlay(index)` — privilege `CanPlayOnline`, upgrades an existing user to full online login.
- BP: `UAsyncAction_CommonUserInitialize::InitializeForLocalPlay / LoginForOnlinePlay`.

Internal state machine per context: try **TransferPlatformAuth** (OSSv2 only) → **AutoLogin** → **ShowLoginUI**; then **QueryUserPrivilege**; if crossplay, repeat for the service context. Completion: `UCommonUserInfo.InitializationState` → `LoggedInOnline / LoggedInLocalOnly / FailedtoLogin`; broadcasts `OnUserInitializeComplete` + the per-request delegate. Failures raise `SendSystemMessage` → `UCommonGameInstance` shows an error dialog (suppress with `bSuppressLoginErrors` to handle yourself).

Press-start/splitscreen: `ListenForLoginKeyInput(AnyUserKeys, NewUserKeys, Params)` hooks viewport input; the pressing input device maps to the next local-player slot. `ShouldWaitForStartInput()` is false on single-online-user platforms (trait tag `Platform.Trait.SingleOnlineUser`) — auto-login player 0 then.

## Session lifecycle

**Host**: `UserFacingExperience->CreateHostingRequest()` → `HostSession(PC, Request)`. Offline mode → immediate `ServerTravel`. Online → create OSS session (settings: `SETTING_GAMEMODE`, `SETTING_MAPNAME`, session template `"GameSession"`, `SETTING_ONLINESUBSYSTEM_VERSION`) → on success `ServerTravel(PendingTravelURL)`. Travel URL = map package path + `?listen` + each `ExtraArgs` KVP — **the experience rides as `?Experience=`**, consumed server-side by the experience loader (ue-lyra-experiences).

**Find/Join**: `CreateOnlineSearchSessionRequest()` → `FindSessions(PC, Req)` → `OnSearchFinished` → iterate `Results` (`GetStringSetting(SETTING_GAMEMODE/MAPNAME)`, ping, open slots) → `JoinSession(PC, Result)` → OSS join → `InternalTravelToSession`: resolve connect string, broadcast `OnPreClientTravelEvent` (Lyra appends encryption token here), `ClientTravel(URL, TRAVEL_Absolute)`.

**QuickPlay**: `QuickPlaySession(PC, HostRequest)` — search, join first result, else host it yourself.

**Invites**: platform overlay → `OnUserRequestedSessionEvent` → `UCommonGameInstance::SetRequestedSession` → join now or return-to-menu-then-join (frontend's `FlowStep_TryJoinRequestedSession`).

**Dedicated server**: `ALyraGameMode::TryDedicatedServerLogin` (NM_DedicatedServer + default map) → best-effort `TryToLoginForOnlinePlay(0)` → `HostDedicatedServerMatch` resolves a UserFacingExperience from `-UserExperience=`/`-Playlist=` args and hosts.

## OSSv1 vs OSSv2

Compile-time switch: `CommonUser.Build.cs` `bUseOnlineSubsystemV1 = true` → defines `COMMONUSER_OSSV1`. **Lyra ships with OSSv1 compiled.** Every subsystem forks on `#if COMMONUSER_OSSV1` (types, contexts, session results, create/join internals). When extending: keep both branches compiling; v1 has no TransferPlatformAuth; v2 stubs privileges to Available; the `SETTING_ONLINESUBSYSTEM_VERSION` filter prevents v1/v2 builds from matching each other's sessions.

## Backend switching (EOS / Steam / NULL) — full config detail in references/oss-config.md

Selected by **build target + CustomConfig folder**, not code: `LyraGameEOS.Target.cs` sets `CustomConfig="EOS"` (merges `Config/Custom/EOS/DefaultEngine.ini`), `LyraGameSteam` likewise. Base config has `DefaultServices=Null` → **NULL OSS/LAN by default**. Matching `LyraServer*` targets exist for dedicated servers.

## Recipes

**Host a chosen experience from UI/BP**: `UserFacingExperience->CreateHostingRequest(WorldContext)` → tweak `OnlineMode/MaxPlayerCount/ExtraArgs` → `HostSession(PC, Request)`; bind `K2_OnCreateSessionCompleteEvent`.

**Press-start / login screen**: model on `ULyraFrontendStateComponent`: skip if player 0 already initialized; if `!ShouldWaitForStartInput()` auto-`TryToInitializeForLocalPlay(0, {}, false)`; else push the press-start widget and initialize on key input.

**Server browser**: search request → `FindSessions` → results list → `JoinSession`. LAN: set `OnlineMode=LAN` on the search request.

**Privilege check**: cached `UserInfo->GetPrivilegeAvailability(CanPlayOnline)`; active acquisition = `TryToLoginForOnlinePlay`; react to loss via `OnUserPrivilegeChanged`.

**Custom error handling**: `Params.bSuppressLoginErrors=true` + inspect the completion delegate; or bind `OnHandleSystemMessage`.

**Lyra-based project on EOS/Steam**: copy the `*EOS`/`*Steam` targets, fill `Config/Custom/EOS/DefaultEngine.ini` product/artifact IDs, keep lobby schema attributes in sync with custom `SETTING_*` keys — see references/oss-config.md.

## Gotchas

- **NULL by default**: without a CustomConfig, online browse/join does nothing meaningful. PIE/LAN only.
- Player 0 can never be a guest; guest ids are OSSv1-only.
- Session name is hard-coded `NAME_GameSession`; `MapID` must be a registered primary asset (AssetManager resolves the package path).
- **Join success broadcasts before travel** — a travel failure won't surface as a join failure (engine TODO). Don't treat `OnJoinSessionComplete` as "in the map".
- Steam config disables reservation beacons (`bUseBeacons=false` — SteamSockets can't carry beacon connections); don't assume the beacon flow runs everywhere.
- PIE: travel-failure and post-load-map handlers guard against wrong world/instance; advertised map strips the PIE prefix.
- Subclassing `UCommonUserSubsystem`/`UCommonSessionSubsystem` silently replaces the base (its `ShouldCreateSubsystem` defers to derived classes) — intended extension path, but surprising if accidental.
- Login params are locked once a login starts (device/user changes rejected mid-flight).

## Cross-system touchpoints

- **Experiences**: `UserFacingExperienceDefinition` bridges UI → session → `?Experience=` URL → experience load (ue-lyra-experiences).
- **UI**: errors via `UCommonMessagingSubsystem` dialogs on the Modal layer; frontend flow pushes to `PrimaryGameLayout` (ue-lyra-ui).
- **GameInstance**: `UCommonGameInstance::Init` binds everything; Lyra adds encryption + settings loading.

## Verification Checklist

从上面 Gotchas 提炼，每条可在代码或编辑器里查到真假：

- [ ] 后端不是 NULL 时才指望 browse/join 有意义；NULL 下已确认只走 PIE/LAN（查 `DefaultEngine.ini` 的 CustomConfig）
- [ ] 没有把 `OnJoinSessionComplete` 当作「已进图」——travel 失败不会冒成 join 失败，已单独处理 travel 失败
- [ ] `MapID` 指向的是**已注册的 primary asset**（AssetManager 能解析出包路径），不是裸路径字符串
- [ ] 未硬编码 session 名；沿用 `NAME_GameSession`
- [ ] 若用 Steam：已知 `bUseBeacons=false`，代码里没有假设预约 beacon 流程一定会跑
- [ ] 子类化 `UCommonUserSubsystem` / `UCommonSessionSubsystem` 是**有意**的（它会静默顶掉基类）
- [ ] 登录开始后没有再改 login params（device/user 中途变更会被拒）
- [ ] 选定 OSSv1 还是 OSSv2 有明确理由，且两条码路没混用
- [ ] 引擎 API 签名已对 `engine-path.local` 的 5.8 源码核实（见 `/learn-engine-api`）

## References

- `references/oss-config.md` — exact ini keys and target setup for EOS, Steam, EOS+Steam, dedicated servers. Read whenever configuring a backend.
- `ue-anti-cheat-surface` — 联机一旦落地，信任边界从这里读；本条只负责「连上」。
