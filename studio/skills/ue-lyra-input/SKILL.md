---
name: ue-lyra-input
description: 'Lyra architecture (★ layer 1, every project) for gameplay input: Enhanced Input through Lyra''s input stack, InputTag to ASC. Triggers on LyraInputConfig, LyraInputComponent, InputTag, IMC, key rebinding, aim sensitivity, key press doesn''t activate ability. 中文触发：改键/键位重绑定/输入配置/按键不触发技能。'
user-invocable: true
metadata:
  argument-hint: '[input action, mapping or binding question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-lyra-input/SKILL.md
---

> **DSH invocation:** `/ue-lyra-input [input action, mapping or binding question]`

# Lyra Input System (Enhanced Input)

> Facts in this skill were verified against the Lyra 5.8 source (file paths cited throughout). Trust them without re-deriving from source; open project files only to confirm project-local customizations or content assets. 本文结论已经过源码核验，无需重复验证。
> **Path base.** `Source/LyraGame/...` and `Plugins/...` paths are relative to the Lyra sample of the project's engine version: `<ENGINE>/Samples/Games/Lyra` in an engine source checkout (Launcher installs do not include it). A project without a `LyraGame` module carries the same classes under its own prefix. 路径相对引擎源码里的 `Samples/Games/Lyra`；没有 LyraGame 模块的项目用本项目前缀的同构类。


Lyra binds nothing in `SetupPlayerInputComponent`. Input is data-driven and assembled at runtime by `ULyraHeroComponent` once the InitState chain says everything exists. Two flavors of binding:

- **Native actions** — tag → C++ handler (move, look, crouch).
- **Ability actions** — tag → generic pressed/released handlers → ASC. One pair of handlers services every ability; no per-ability code. 按键→Tag→ASC，加新技能键不用写绑定代码。

## Activation / 何时用

- **Mandatory（Lyra 架构，★ 第 1 层）** —— 给能力 / 玩法动作接输入时：一律 InputConfig（InputAction → InputTag）→ ASC，不对能力直接 `BindAction`
- Trigger —— 想做 tag 驱动的输入→能力路由（加新技能键不用写绑定代码）
- Trigger —— 按键重绑与持久化、按玩法模式叠加输入

**不适用**：Enhanced Input 本身的用法 → `ue-input-system`。工程若已有自己的输入 tag 常量表 + `AbilityInputTagPressed/Released` 一类的路由入口，那是与 Lyra 同源但类名不同的实现——**读模式，不抄类名**，照抄 Lyra 类名会引到不存在的符号。


## The config wiring (the single most important fact)

`Config/DefaultInput.ini` names the classes the engine instantiates:

```ini
DefaultPlayerInputClass=/Script/LyraGame.LyraPlayerInput
DefaultInputComponentClass=/Script/LyraGame.LyraInputComponent
[/Script/EnhancedInput.EnhancedInputDeveloperSettings]
bEnableUserSettings=True
UserSettingsClass=/Script/LyraGame.LyraInputUserSettings
DefaultPlayerMappableKeyProfileClass=/Script/LyraGame.LyraPlayerMappableKeyProfile
```

Porting to another project starts with replicating these entries. Without `ULyraInputComponent` as the input component class, ability binding ensures/fails.

## Key classes

| Class | File (Source/LyraGame/) | Role |
|---|---|---|
| `ULyraInputConfig` | `Input/LyraInputConfig.h` | DataAsset: `NativeInputActions` + `AbilityInputActions`, both arrays of `{UInputAction*, FGameplayTag InputTag}` |
| `ULyraInputComponent` | `Input/LyraInputComponent.h` | `UEnhancedInputComponent` subclass; templated `BindNativeAction` / `BindAbilityActions` / `RemoveBinds` |
| `ULyraHeroComponent` | `Character/LyraHeroComponent.h` | Assembles everything in `InitializePlayerInput`; owns `Input_*` handlers |
| `ULyraInputUserSettings` | `Input/LyraInputUserSettings.h` | `UEnhancedInputUserSettings` subclass (extension point for saved input settings) |
| `ULyraPlayerMappableKeyProfile` | `Input/LyraPlayerMappableKeyProfile.h` | Key profile for rebinding |
| `ULyraInputModifiers` (4 classes) | `Input/LyraInputModifiers.h` | Settings-driven modifiers: SettingBasedScalar, DeadZone, GamepadSensitivity, AimInversion |
| `ULyraAimSensitivityData` | `Input/LyraAimSensitivityData.h` | Enum→float sensitivity table |
| `UGameFeatureAction_AddInputContextMapping` | `GameFeatures/` | Per-experience IMCs (+ registers them with user settings) |
| `UGameFeatureAction_AddInputBinding` | `GameFeatures/` | Per-experience extra `ULyraInputConfig`s |
| `ULyraSettingKeyboardInput` | `Settings/CustomSettings/` | One rebindable-key row in the settings UI |

## Init chain

`ULyraHeroComponent::InitializePlayerInput` (runs at InitState DataInitialized, locally-controlled players only):

1. `Subsystem->ClearAllMappings()` on the EnhancedInput local-player subsystem (clean slate — anything added earlier for this player is wiped; re-add after).
2. Read `PawnData->InputConfig`.
3. For each entry in `DefaultInputMappings`: if `bRegisterWithSettings` → register IMC with `UEnhancedInputUserSettings` **and** `AddMappingContext(IMC, Priority)`. (Careful: in the HeroComponent loop, AddMappingContext is *inside* the bRegisterWithSettings branch; in the GameFeature action it always runs. Same field, divergent semantics.)
4. `BindAbilityActions(InputConfig, this, &Input_AbilityInputTagPressed, &Input_AbilityInputTagReleased, handles)` — binds Triggered+Completed for every ability action, passing the InputTag as a bound argument.
5. `BindNativeAction` per movement tag: `InputTag.Move`→`Input_Move`, `InputTag.Look.Mouse`, `InputTag.Look.Stick`, `InputTag.Crouch`, `InputTag.AutoRun` (tags in `LyraGameplayTags.cpp`).
6. Set `bReadyToBindInputs=true`, fire `NAME_BindInputsNow` extension events on controller and pawn — the rendezvous point for GameFeature input actions.

## Key press → ability

```
Key → EnhancedInput → IA Triggered/Completed
  → HeroComponent::Input_AbilityInputTagPressed/Released(InputTag)
  → LyraASC->AbilityInputTagPressed(Tag)      (records spec handles)
  → LyraPlayerController::PostProcessInput → ASC::ProcessAbilityInput (per frame)
  → matches spec DynamicSpecSourceTags.HasTagExact(Tag), honors ActivationPolicy
```

The tag→ability mapping lives on the **granted ability spec** (set by the AbilitySet), not in the InputConfig. InputConfig only maps tag→InputAction. Debugging "key does nothing": check (a) IMC maps key→IA, (b) InputConfig pairs IA→tag, (c) an AbilitySet granted an ability with that same tag, (d) the pawn's input component class is LyraInputComponent, (e) ability's activation policy/tags allow it.

## Input modifiers (settings-driven)

All four pull live values from `ULyraSettingsShared` (via `LocalPlayer->GetSharedSettings()`) inside `ModifyRaw_Implementation` — settings apply instantly, no re-apply step:
- `ULyraSettingBasedScalar` — scales axes by named double properties (mouse sensitivity X/Y) looked up reflectively.
- `ULyraInputModifierDeadZone` — radial/axial dead zone from move/look stick settings, rescaled to full range.
- `ULyraInputModifierGamepadSensitivity` — preset enum → float via `ULyraAimSensitivityData` (separate presets for normal vs targeting/ADS).
- `ULyraInputModifierAimInversion` — flips axes from invert settings.

Put these on the IMC's look mappings. Note `ULyraSettingsShared::ApplyInputSensitivity()` is intentionally empty — sensitivity is *pulled* by modifiers, never *pushed*.

## Key rebinding & persistence

Uses Enhanced Input User Settings + Mappable Key Profiles (not legacy action mappings):
- IMCs registered with user settings (HeroComponent or GameFeature action with `bRegisterWithSettings`) expose their mappable rows.
- Rows need `PlayerMappableKeySettings` on the InputAction (name, display name, `GetDisplayCategory()` for grouping; `ULyraPlayerMappableKeySettings` adds tooltip metadata).
- The settings screen (`LyraGameSettingRegistry_MouseAndKeyboard.cpp`) auto-generates a `ULyraSettingKeyboardInput` row per mappable row, filtered to KBM keys via `FPlayerMappableKeyQueryOptions{KeyToMatch=EKeys::W, bMatchBasicKeyTypes=true}`.
- Rebind: `Settings->MapPlayerKey(FMapPlayerKeyArgs{MappingName, Slot, NewKey}, ...)`; gamepad keys rejected in the KBM screen. Reset: `ResetAllPlayerKeysInRow`.
- Persistence: `ULyraSettingsShared::SaveSettings()` triggers `UserSettings->AsyncSaveSettings()` — Enhanced Input saves through its own system, merely triggered alongside Lyra's.

## Per-experience input (GameFeature actions)

- **Add Input Mapping** (`AddInputContextMapping`): IMC + priority + bRegisterWithSettings. Registers with settings at plugin Registering (so keys show in rebind UI before activation); adds the IMC to local players on activation.
- **Add Input Binds** (`AddInputBinding`): extra `ULyraInputConfig`s bound via `HeroComponent->AddAdditionalInputConfig` when `NAME_BindInputsNow` fires. **Warning**: `RemoveAdditionalInputConfig` is an unimplemented TODO — extra ability binds are not torn down on plugin deactivation.

Higher IMC priority wins key conflicts; GameFeature IMCs typically outrank the base `IMC_Default`.

## Recipes

**New native action**: create `IA_Foo` + `InputTag.Foo` (UE_DEFINE_GAMEPLAY_TAG), add to InputConfig's NativeInputActions, map key in IMC, add handler on HeroComponent (or your pawn component), bind in `InitializePlayerInput` with `BindNativeAction(InputConfig, Tag, ETriggerEvent::Triggered, this, &ThisClass::Input_Foo, false)`.

**New ability input**: create `IA_Bar` + `InputTag.Ability.Bar`, add to InputConfig's **AbilityInputActions** (auto-bound — zero C++), map key in IMC, grant the ability via an AbilitySet carrying the same InputTag. Set the ability's ActivationPolicy.

**Experience-specific controls**: GameFeature plugin → Add Input Mapping action (IMC, priority>0) + optionally Add Input Binds (extra InputConfig). See ShooterCore's `IMC_ShooterGame` for reference content.

**Rebindable key**: give the IA `PlayerMappableKeySettings` and ensure its IMC registers with user settings — the settings row auto-generates.

**Gamepad feel**: edit the `ULyraAimSensitivityData` asset; ensure look mappings carry GamepadSensitivity (+DeadZone+AimInversion) modifiers.

## Gotchas

- `ClearAllMappings()` runs on every pawn init — IMCs added outside the HeroComponent flow are wiped on respawn. Add via PawnData/GameFeature instead.
- Ability activation is deferred to `PostProcessInput` — never assume same-callstack activation from the key event.
- Bindings are tracked by handle (`RemoveBinds`), not `ClearBindingsForObject`.
- Bots and simulated proxies skip input init entirely (guarded in CanChangeInitState).
- Switching gamepad input API (XInput vs GameInput) requires a restart; controller button glyphs come from `SetControllerPlatform`.
- `ULyraPlayerInput` skips its latency-marker hookup on CDOs — copy the `RF_ClassDefaultObject` guard when extending it.

## Verification Checklist

- [ ] 输入分成了 native actions（tag→C++ 处理器）与 ability actions（tag→ASC）两类，职责不混
- [ ] 加新能力键**不需要写新的绑定代码** —— 这是该模式成立的判据
- [ ] InputTag 确实落进了 ability spec 的 tag 容器，ASC 每帧的处理能查到
- [ ] 重绑设置有持久化，且注册时机早于 UI 展示
- [ ] ⚠️ 若用 GameFeature 的 Add Input Binds：知道 **`RemoveAdditionalInputConfig` 是未实现的 TODO** —— 插件停用时额外绑定不会被拆除，需自行处理
- [ ] 连招路径（GAS + 输入缓冲时）：`AbilitySpecInputPressed` 之外还调了 `InvokeReplicatedEvent(InputPressed)`


## Cross-system touchpoints

- **GAS** (ue-gameplay-abilities): the InputTag lands in ability spec DynamicSpecSourceTags via AbilitySets; ProcessAbilityInput honors ActivationPolicy.
- **Experiences** (ue-lyra-experiences): PawnData carries the base InputConfig; GameFeature actions layer per-experience input; `NAME_BindInputsNow` is the sync point. Hook map and source-cited card `E.input.imc` (UE 5.8.4): `ue-lyra-experiences` → `references/lyra-distill-5.8/06-cross-cutting-gas-input-ui.md`.
- **Settings UI** (ue-lyra-ui): sensitivity/invert/deadzone live in `ULyraSettingsShared`; rebind rows auto-generate in the registry.
