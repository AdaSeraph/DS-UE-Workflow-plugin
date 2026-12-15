# Lyra Settings Architecture (GameSettings plugin + two stores)

## Two persistence stores — pick deliberately

| Store | Class | Persists to | Use for |
|---|---|---|---|
| **Local** | `ULyraSettingsLocal` (UGameUserSettings) | machine `GameUserSettings.ini` | resolution, quality, frame limits, audio devices/volumes, perf stats — anything hardware-bound |
| **Shared** | `ULyraSettingsShared` (ULocalPlayerSaveGame) | per-user SaveGame (cloud-safe) | colorblind, subtitles, language, force feedback, sensitivity/invert/deadzones — anything user-preference |

`ULyraLocalPlayer::GetLocalSettings()` / `GetSharedSettings()` are the accessors everything uses. Shared mutations go through `ChangeValueAndDirty()` (dirties + broadcasts `OnSettingChanged`); values only hit disk on `SaveSettings()`. 本机硬件设置进 ini，用户偏好进 SaveGame（可云同步）。

## GameSettings plugin model

- `UGameSetting` — base: DevName, DisplayName, rich description, edit conditions, dependencies.
- `UGameSettingCollection` / `CollectionPage` — tree containers (tabs/pages).
- Value types: `UGameSettingValueDiscreteDynamic_Bool/Number/Enum/Color/Vector2D`, `UGameSettingValueScalarDynamic` (sliders + format functions), `UGameSettingAction` (buttons), plus custom subclasses (e.g. `ULyraSettingKeyboardInput`).
- **Dynamic data sources**: `FGameSettingDataSourceDynamic` wraps a property path resolved against the LocalPlayer. Lyra's macros build them:

```cpp
Setting->SetDynamicGetter(GET_LOCAL_SETTINGS_FUNCTION_PATH(GetOverallVolume));
Setting->SetDynamicSetter(GET_LOCAL_SETTINGS_FUNCTION_PATH(SetOverallVolume));
// or GET_SHARED_SETTINGS_FUNCTION_PATH(...) → routes to ULyraSettingsShared
```
The macro choice **is** the persistence choice.

- **Edit conditions** (`EditCondition/` dir): `FWhenPlatformHasTrait::KillIfMissing/DisableIfMissing(TAG_Platform_Trait_X, reason)` (CommonUI platform traits), `FWhenPlayingAsPrimaryPlayer::Get()`, `FWhenCondition(lambda)`.

## Registry

`ULyraGameSettingRegistry` (per LocalPlayer, `::Get(LP)`) builds five collections in `LyraGameSettingRegistry_{Video,Audio,Gameplay,MouseAndKeyboard,Gamepad}.cpp`. `SaveChanges` applies+saves **both** stores. UI (`ULyraSettingScreen` + GameSettingPanel/ListView/DetailView + `GameSettingVisualData` asset) auto-generates rows from the registry — adding a setting requires **no bespoke widget**.

## Recipe: new setting end-to-end

1. **Storage**: add property + UFUNCTION getter/setter on `ULyraSettingsLocal` (machine) or `ULyraSettingsShared` (per-user; use `ChangeValueAndDirty` in the setter).
2. **Registry entry** in the matching `LyraGameSettingRegistry_*.cpp`:
```cpp
UGameSettingValueDiscreteDynamic_Bool* Setting = NewObject<UGameSettingValueDiscreteDynamic_Bool>();
Setting->SetDevName(TEXT("MyFeature"));
Setting->SetDisplayName(LOCTEXT("MyFeature_Name", "My Feature"));
Setting->SetDescriptionRichText(LOCTEXT("MyFeature_Desc", "What it does."));
Setting->SetDynamicGetter(GET_SHARED_SETTINGS_FUNCTION_PATH(GetMyFeatureEnabled));
Setting->SetDynamicSetter(GET_SHARED_SETTINGS_FUNCTION_PATH(SetMyFeatureEnabled));
Setting->SetDefaultValue(GetDefault<ULyraSettingsShared>()->GetMyFeatureEnabled());
Setting->AddEditCondition(FWhenPlayingAsPrimaryPlayer::Get());
MyCollection->AddSetting(Setting);
```
3. **Consume**: read the value where needed; for input-feel settings prefer the pull-live pattern (Lyra input modifiers read shared settings every frame — zero apply plumbing).
4. Sliders: `UGameSettingValueScalarDynamic` + `SetDisplayFormat(UGameSettingValueScalarDynamic::ZeroToOnePercent)` etc.

## Key-rebind rows

`LyraGameSettingRegistry_MouseAndKeyboard.cpp` auto-generates `ULyraSettingKeyboardInput` rows from Enhanced Input user-settings mappable rows, filtered to KBM keys via `FPlayerMappableKeyQueryOptions{KeyToMatch=EKeys::W, bMatchBasicKeyTypes=true}`, grouped by `GetDisplayCategory()`. See ue-lyra-input for the registration side.

## Gotchas

- Shared settings are **async-loaded**; `ULyraGameSettingRegistry::IsFinishedInitializing` gates the screen until ready.
- Forgetting `SaveSettings()` = settings revert on restart (the registry's `SaveChanges` handles it; custom flows must too).
- Edit-condition "Kill" removes the row entirely on platforms missing the trait; "Disable" grays it with the reason text.
- `ApplySettings` on Local also triggers Enhanced Input user-settings save — don't duplicate.
