---
name: ue-editor-tools
description: Extending and scripting the Unreal Editor. Triggers on editor utility widget, Blutility, detail customization, editor mode, UToolMenus, Editor Python, -run=pythonscript, asset import, batch rename, redirectors, migrate, BuildCookRun. 中文触发：编辑器工具/编辑器扩展/细节面板定制/编辑器 Python/批量处理资产/导入资产/批量改名/重定向器/迁移资产/命令行打包。
user-invocable: true
metadata:
  version: 1.4.0
  provenance: 'references/content-import-organize.md ported from ueboxai/uebox resources/skills/ue-content-import-organize @ dc7d643, merged 2026-10-21 (upstream plugin-only behaviour left out); references/scenario-expert/ + references/scenario-pipeline-automation/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-expert, scenario-unreal-pipeline-automation @ 5a7460b (toolkit in tools/scenario-unreal/), merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md; references/monolith-editor-api-map/ distilled from tumourlove/monolith 0.24.x @ 4548266 (README.md + reflection-layer.md hand-written; gen-*.md by tools/ue-ecosystem/monolith_api_map.py) — record: docs/engine-reference/unreal/ue-knowledge-distillation-merge.md'
  upstream-license: Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 tumourlove, tumourlove/monolith) for references/monolith-editor-api-map/
  verified: 'upstream ran the import → audit → cleanup job end to end on UE 5.5.4; not re-verified here — the pinned engine wins on conflict; references/scenario-*/ are UNVERIFIED: upstream targets UE 5.8 on macOS and ran nothing inside Unreal'
  argument-hint: '[editor tooling question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-editor-tools/SKILL.md
---

> **DSH invocation:** `/ue-editor-tools [editor tooling question]`

# UE Editor Tools

You are an expert in extending the Unreal Editor with custom tools and workflows.

## Activation / 何时用

- Trigger —— 做编辑器扩展：Editor Utility Widget、Blutility、细节面板定制、自定义编辑器模式、资产类型、编辑器子系统、菜单/工具栏扩展
- Trigger —— 想把重复的内容操作自动化（批量改资产属性之类）
- Trigger —— 导入外部文件并验收（尺寸/轴向/枢轴/碰撞/sRGB）、第三方包材质全坏、同名内嵌贴图互相覆盖、批量改名移动、命名审计、重定向器、迁移、DataTable 批改、整包删除 → `references/content-import-organize.md`
- Trigger —— 给一件编辑器活选**执行通道**（运行中编辑器的 Python Remote Execution / 无头 `-run=pythonscript` / Remote Control / 控制台 / commandlet 与 UAT）、「数字 + 截图」才算完成的闭环、5.8 脚本陷阱（`EditorLevelLibrary`、Remote Control 调用被拒、Substrate 发黑、MRQ 预设）→ `references/scenario-expert/`（先读 `overview.md`；工具函数 ↔ 引擎调用见 `toolkit-map.md`）
- Trigger —— 从 Maya / ZBrush / Blender 批量导入或重导 FBX / USD / OBJ / glTF、Interchange 管线与导入预设、按资产类别设 Nanite / 碰撞 / LOD、数据校验器、`BuildCookRun` / RunUAT 命令行打包与 CI → `references/scenario-pipeline-automation/`
- Trigger —— 要 UE 5.8 口径的全文，或「Deprecated — do not use」替换表（上游 quodsoler 2.0 重写版） → `references/quodsoler-5.8/overview.md`
- Trigger —— 用 C++ 写编辑器自动化：「新建蓝图/加变量/放节点/连线/编译」「建材质/连到 Base Color/设实例参数」「加 Niagara 发射器/设模块输入」「加动画通知/状态机/重定向」该调哪个引擎 API、什么顺序、哪个 Build.cs 模块 → `references/monolith-editor-api-map/README.md`（意图 → 编辑器 C++ 调用字典；545 个 Monolith action 的逐条证据在 `gen-*.md`）
- Trigger —— 从工具/JSON 用反射写任意 `UPROPERTY`（嵌套路径、枚举、容器、实例化子对象）→ `references/monolith-editor-api-map/reflection-layer.md`

**不适用**：运行时 UI → `ue-ui-umg-slate`；模块与 Build.cs 基础 → `ue-module-build-system`。若项目已接 UE MCP 通道（可直接改资产属性），先确认要做的事 MCP 是否已经能做（montage 段/notify、AnimGraph 节点 MCP **做不到**，需要编辑器工具或手工）。


## Context

Read the project context（工程自带的 `<STUDIO>/STUDIO.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞） for editor module structure, engine version, team workflows, and project-specific conventions before providing guidance.

## Before You Start

Ask which area the user needs if not clear:
- **Editor Utility Widget** — UMG panel run from editor right-click
- **Blutility** — UAssetActionUtility or UActorActionUtility scripted actions
- **Detail Customization** — Custom property panel (IDetailCustomization / IPropertyTypeCustomization)
- **Custom Editor Mode** — Viewport mode with specialized interaction (FEdMode)
- **Asset Type Actions** — Content Browser integration for a custom asset type
- **Editor Subsystem** — Editor-lifetime singleton (UEditorSubsystem)
- **Menu / Toolbar Extension** — UToolMenus additions to main menu, toolbars, context menus

---

## Editor Module Setup

All editor-extending code must live in a module with `"Type": "Editor"`. Never put `UnrealEd` / `PropertyEditor` includes in a Runtime module without `#if WITH_EDITOR` guards.

```json
{ "Name": "MyGameEditor", "Type": "Editor", "LoadingPhase": "PostEngineInit" }
```

```csharp
// MyGameEditor.Build.cs — key dependencies
PrivateDependencyModuleNames.AddRange(new string[] {
    "Core", "CoreUObject", "Engine", "UnrealEd",
    "Slate", "SlateCore", "EditorStyle",
    "PropertyEditor",   // IDetailCustomization, IPropertyTypeCustomization
    "EditorSubsystem",  // UEditorSubsystem
    "Blutility",        // UEditorUtilityWidget, UAssetActionUtility
    "ToolMenus",        // UToolMenus
    "AssetTools",       // FAssetTypeActions_Base
    "MyGame"
});
```
Module skeleton — every registration in `StartupModule` must be mirrored in `ShutdownModule`:
```cpp
IMPLEMENT_MODULE(FMyGameEditorModule, MyGameEditor)

void FMyGameEditorModule::StartupModule()
{
    FPropertyEditorModule& PropMod =
        FModuleManager::LoadModuleChecked<FPropertyEditorModule>("PropertyEditor");
    PropMod.RegisterCustomClassLayout(
        UMyDataAsset::StaticClass()->GetFName(),
        FOnGetDetailCustomizationInstance::CreateStatic(
            &FMyDataAssetCustomization::MakeInstance));
    PropMod.NotifyCustomizationModuleChanged();

    UToolMenus::RegisterStartupCallback(
        FSimpleMulticastDelegate::FDelegate::CreateRaw(
            this, &FMyGameEditorModule::RegisterMenus));
}

void FMyGameEditorModule::ShutdownModule()
{
    if (FModuleManager::Get().IsModuleLoaded("PropertyEditor"))
    {
        FModuleManager::GetModuleChecked<FPropertyEditorModule>("PropertyEditor")
            .UnregisterCustomClassLayout(UMyDataAsset::StaticClass()->GetFName());
    }
    UToolMenus::UnRegisterStartupCallback(this);
    if (UToolMenus* TM = UToolMenus::TryGet()) { TM->UnregisterOwner(this); }
}
```

> Full boilerplate with asset type actions, editor modes, and factory: `references/editor-module-setup.md`

---

## Editor Utility Widgets

`UEditorUtilityWidget` (from `EditorUtilityWidget.h`) extends `UUserWidget` for editor-only UMG panels. Create as a Blueprint subclass (right-click Content Browser > Editor Utilities > Editor Utility Widget). **Run**: right-click the widget asset > Run Editor Utility Widget. Or subclass in C++:

```cpp
#pragma once
#include "EditorUtilityWidget.h"
#include "MyEditorUtilityWidget.generated.h"

UCLASS()
class MYGAMEEDITOR_API UMyEditorUtilityWidget : public UEditorUtilityWidget
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category = "My Tools")
    void BatchRenameSelectedAssets(const FString& Prefix);
};

// .cpp
void UMyEditorUtilityWidget::BatchRenameSelectedAssets(const FString& Prefix)
{
    for (UObject* Asset : UEditorUtilityLibrary::GetSelectedAssets())
    {
        if (Asset)
        {
            const FString Src = Asset->GetOutermost()->GetName(); // e.g. /Game/Folder/OldName
            UEditorAssetLibrary::RenameAsset(Src, FPaths::GetPath(Src) / Prefix + TEXT("_") + Asset->GetName());
        }
    }
}
```

Key `UEditorUtilityLibrary` functions (from `EditorUtilityLibrary.h`):

| Function | Purpose |
|---|---|
| `GetSelectedAssets()` | Currently selected Content Browser assets |
| `GetSelectedAssetsOfClass(UClass*)` | Filter selection by class |
| `UEditorAssetLibrary::DeleteAsset(Path)` | Delete asset; `RenameAsset` for move/rename |
| `GetSelectionSet()` | Selected level actors |
| `SyncBrowserToFolders(TArray<FString>)` | Sync content browser view |

**Content browser filters**: Use `FARFilter` with `IAssetRegistry::GetAssets` for programmatic asset queries by class, path, or tags.

Open a widget programmatically:

```cpp
GEditor->GetEditorSubsystem<UEditorUtilitySubsystem>()
    ->SpawnAndRegisterTab(LoadObject<UEditorUtilityWidgetBlueprint>(
        nullptr, TEXT("/Game/EditorWidgets/BP_MyTool")));
```

---

## Blutility: Scripted Actions

### UAssetActionUtility — Asset Right-Click Actions

Any `UFUNCTION(CallInEditor)` on a `UAssetActionUtility` subclass appears in the Content Browser context menu. Set `SupportedClasses` in Class Defaults to filter by asset type.

```cpp
#pragma once
#include "AssetActionUtility.h"   // Engine/Source/Editor/Blutility/Classes/AssetActionUtility.h
#include "MyAssetActionUtility.generated.h"

UCLASS()
class MYGAMEEDITOR_API UMyAssetActionUtility : public UAssetActionUtility
{
    GENERATED_BODY()
public:
    UFUNCTION(CallInEditor, Category = "My Tools")
    void SetTextureCompressionToUI()
    {
        for (UObject* Asset : UEditorUtilityLibrary::GetSelectedAssets())
        {
            if (UTexture2D* Tex = Cast<UTexture2D>(Asset))
            {
                Tex->CompressionSettings = TC_EditorIcon;
                Tex->MarkPackageDirty();
                Tex->PostEditChange();
            }
        }
    }
};
```

### UActorActionUtility — Actor Right-Click Actions

Same pattern for level actors. Both `UAssetActionUtility` and `UActorActionUtility` inherit from `UEditorUtilityObject`, the base class for all Blutility actions.

---

## Detail Customizations

### Class Customization — IDetailCustomization

```cpp
class FMyDataAssetCustomization : public IDetailCustomization
{
public:
    static TSharedRef<IDetailCustomization> MakeInstance();
    virtual void CustomizeDetails(IDetailLayoutBuilder& DetailBuilder) override;
    // Override the TSharedPtr overload too — store WeakBuilder for async ForceRefreshDetails
    virtual void CustomizeDetails(const TSharedPtr<IDetailLayoutBuilder>& DetailBuilder) override;
private:
    TWeakPtr<IDetailLayoutBuilder> WeakBuilder;
};
// In CustomizeDetails: EditCategory, AddProperty, AddCustomRow, HideCategory
// Register: PropMod.RegisterCustomClassLayout(UMyClass::StaticClass()->GetFName(), ...MakeInstance)
// Unregister in ShutdownModule: PropMod.UnregisterCustomClassLayout(...)
```

### Struct Customization — IPropertyTypeCustomization

```cpp
class FMyStructCustomization : public IPropertyTypeCustomization
{
public:
    static TSharedRef<IPropertyTypeCustomization> MakeInstance();
    virtual void CustomizeHeader(TSharedRef<IPropertyHandle> Handle,
        FDetailWidgetRow& HeaderRow, IPropertyTypeCustomizationUtils& Utils) override;
    virtual void CustomizeChildren(TSharedRef<IPropertyHandle> Handle,
        IDetailChildrenBuilder& ChildBuilder, IPropertyTypeCustomizationUtils& Utils) override;
};
// Register: PropMod.RegisterCustomPropertyTypeLayout(FMyStruct::StaticStruct()->GetFName(), ...MakeInstance)
```

> Full implementations, Slate row patterns, IPropertyHandle read/write, NameContent/ValueContent: `references/detail-customization-patterns.md`

---

## Custom Editor Modes

`FEdMode` (from `EdMode.h`) provides specialized viewport interaction. Register globally; only one active per viewport at a time.

```cpp
// MyEditorMode.h
class FMyEditorMode : public FEdMode
{
public:
    static const FEditorModeID EM_MyMode;
    FMyEditorMode();
    virtual void Enter() override;
    virtual void Exit() override;
    virtual bool HandleClick(FEditorViewportClient*, HHitProxy*,
        const FViewportClick&) override;
    virtual bool MouseMove(FEditorViewportClient* ViewportClient,
        FViewport* Viewport, int32 X, int32 Y) override;
    // Use View->DeprojectFVector2D (FSceneView) for world-space ray from pixel coords
    virtual void Render(const FSceneView*, FViewport*,
        FPrimitiveDrawInterface*) override;
    virtual bool UsesToolkits() const override { return true; }
};

// MyEditorMode.cpp
const FEditorModeID FMyEditorMode::EM_MyMode = TEXT("EM_MyEditorMode");

FMyEditorMode::FMyEditorMode()
{
    Info = FEditorModeInfo(EM_MyMode,
        FText::FromString("My Editor Mode"), FSlateIcon(), /*bVisible=*/true);
}

void FMyEditorMode::Enter()
{
    FEdMode::Enter();
    if (!Toolkit.IsValid())
    {
        Toolkit = MakeShareable(new FMyEditorModeToolkit);
        Toolkit->Init(Owner->GetToolkitHost());
    }
}

void FMyEditorMode::Exit()
{
    if (Toolkit.IsValid())
        FToolkitManager::Get().CloseToolkit(Toolkit.ToSharedRef());
    FEdMode::Exit();
}

void FMyEditorMode::Render(const FSceneView* View, FViewport* Viewport,
    FPrimitiveDrawInterface* PDI)
{
    FEdMode::Render(View, Viewport, PDI);
    DrawWireSphere(PDI, FVector::ZeroVector, FLinearColor::Green, 50.f, 16, SDPG_World);
}
```

Register/unregister in module lifecycle:

```cpp
// StartupModule
FEditorModeRegistry::Get().RegisterMode<FMyEditorMode>(
    FMyEditorMode::EM_MyMode, FText::FromString("My Mode"), FSlateIcon(), true);
// ShutdownModule
FEditorModeRegistry::Get().UnregisterMode(FMyEditorMode::EM_MyMode);
```

---

## Asset Type Actions

`FAssetTypeActions_Base` (from `AssetTypeActions_Base.h`) controls Content Browser appearance and context menu for custom asset types.

```cpp
class FMyAssetTypeActions : public FAssetTypeActions_Base
{
public:
    virtual FText GetName() const override { return FText::FromString("My Asset"); }
    virtual FColor GetTypeColor() const override { return FColor(200, 100, 50); }
    virtual UClass* GetSupportedClass() const override { return UMyAsset::StaticClass(); }
    virtual uint32 GetCategories() override { return EAssetTypeCategories::Misc; }

    virtual void OpenAssetEditor(const TArray<UObject*>& InObjects,
        TSharedPtr<IToolkitHost> EditWithinLevelEditor) override
    {
        for (UObject* Obj : InObjects)
            if (UMyAsset* Asset = Cast<UMyAsset>(Obj))
                MakeShareable(new FMyAssetEditor)->InitMyEditor(
                    EToolkitMode::Standalone, EditWithinLevelEditor, Asset);
    }
};
```

Register in `StartupModule`, keep reference, unregister in `ShutdownModule`.

### FAssetEditorToolkit — Tab-Based Asset Editor Window

```cpp
class FMyAssetEditor : public FAssetEditorToolkit
{
public:
    void InitMyEditor(EToolkitMode::Type Mode, TSharedPtr<IToolkitHost> Host, UMyAsset* Asset);
    virtual FName GetToolkitFName() const override { return "MyAssetEditor"; }
    virtual FText GetBaseToolkitName() const override { return INVTEXT("My Asset Editor"); }
    virtual void RegisterTabSpawners(const TSharedRef<FTabManager>& TabMgr) override;
    virtual void UnregisterTabSpawners(const TSharedRef<FTabManager>& TabMgr) override;
};
// Call InitAssetEditor() inside InitMyEditor to set up the tab layout via FTabManager::NewLayout
```

Query open editors programmatically via `IAssetEditorInstance`:

```cpp
IAssetEditorInstance* Editor = GEditor->GetEditorSubsystem<UAssetEditorSubsystem>()
    ->FindEditorForAsset(MyAsset, /*bFocusIfOpen=*/false);
if (Editor) Editor->FocusWindow(MyAsset);  // CloseWindow(EAssetEditorCloseReason::AssetEditorHostClosed) — no-arg form deprecated 5.3
```

### Asset Factories

`UFactory` subclasses allow the Content Browser's "Add" menu to create new custom assets:

```cpp
UCLASS()
class UMyDataFactory : public UFactory
{
    GENERATED_BODY()
public:
    UMyDataFactory()
    {
        SupportedClass = UMyDataAsset::StaticClass();
        bCreateNew = true;       // appears in "Add" menu
        bEditAfterNew = true;    // opens editor after creation
    }
    virtual UObject* FactoryCreateNew(UClass* InClass, UObject* InParent,
        FName InName, EObjectFlags Flags, UObject* Context,
        FFeedbackContext* Warn) override
    {
        return NewObject<UMyDataAsset>(InParent, InClass, InName, Flags);
    }
};
```

### Custom Thumbnails

```cpp
UCLASS()
class UMyThumbnailRenderer : public UThumbnailRenderer
{
    GENERATED_BODY()
    virtual void Draw(UObject* Object, int32 X, int32 Y, uint32 Width, uint32 Height,
        FRenderTarget* Target, FCanvas* Canvas, bool bAdditionalViewFamily) override;
};
// Register in module startup:
UThumbnailManager::Get().RegisterCustomRenderer(UMyDataAsset::StaticClass(),
    UMyThumbnailRenderer::StaticClass());
```

---

## Editor Subsystems

`UEditorSubsystem` (from `EditorSubsystem.h`) — editor-lifetime singletons, auto-discovered (no registration needed). Access via `GEditor->GetEditorSubsystem<T>()`.

```cpp
UCLASS()
class MYGAMEEDITOR_API UMyEditorSubsystem : public UEditorSubsystem
{
    GENERATED_BODY()
public:
    virtual void Initialize(FSubsystemCollectionBase& Collection) override
    {
        Super::Initialize(Collection);
        FEditorDelegates::PostUndoRedo.AddUObject(this, &UMyEditorSubsystem::OnPostUndoRedo);
    }
    virtual void Deinitialize() override
    {
        FEditorDelegates::PostUndoRedo.RemoveAll(this);
        Super::Deinitialize();
    }
};
```

Built-in subsystems:

| Subsystem | Purpose |
|---|---|
| `UEditorActorSubsystem` | Select, spawn, delete level actors |
| `UEditorAssetSubsystem` | Load, save, duplicate assets |
| `ULevelEditorSubsystem` | Open, save, manage levels |
| `UEditorUtilitySubsystem` | Spawn editor utility widget tabs |

---

## Menu and Toolbar Extensions (UToolMenus)

UToolMenus (UE5+) replaces `FExtender`. Register inside the startup callback so Slate is ready:

```cpp
void FMyGameEditorModule::RegisterMenus()
{
    FToolMenuOwnerScoped OwnerScoped(this);

    // Main menu
    UToolMenu* Menu = UToolMenus::Get()->ExtendMenu("LevelEditor.MainMenu.Window");
    Menu->FindOrAddSection("MyGame").AddMenuEntry("OpenMyPanel",
        FText::FromString("My Panel"), FText::GetEmpty(),
        FSlateIcon(FAppStyle::GetAppStyleSetName(), "Icons.Settings"),
        FUIAction(FExecuteAction::CreateLambda([]() {
            GEditor->GetEditorSubsystem<UEditorUtilitySubsystem>()
                ->SpawnAndRegisterTab(/* WidgetBP */nullptr);
        })));

    // Toolbar button
    UToolMenu* TB = UToolMenus::Get()->ExtendMenu(
        "LevelEditor.LevelEditorToolBar.PlayToolBar");
    TB->FindOrAddSection("MyTools").AddEntry(
        FToolMenuEntry::InitToolBarButton("MyBtn",
            FUIAction(FExecuteAction::CreateLambda([]() {})),
            FText::FromString("My Tool"), FText::GetEmpty(),
            FSlateIcon(FAppStyle::GetAppStyleSetName(), "Icons.Toolbar.Settings")));
}
```

Always unregister: `UToolMenus::UnRegisterStartupCallback(this)` + `TryGet()->UnregisterOwner(this)`.

### Command Registration — TCommands Pattern

```cpp
class FMyCommands : public TCommands<FMyCommands>
{
public:
    FMyCommands() : TCommands("MyEditor", INVTEXT("My Editor"), NAME_None, FAppStyle::GetAppStyleSetName()) {}
    virtual void RegisterCommands() override;
    TSharedPtr<FUICommandInfo> OpenPanel;
};
void FMyCommands::RegisterCommands()
{
    UI_COMMAND(OpenPanel, "My Panel", "Opens the panel", EUserInterfaceActionType::Button, FInputChord());
}
// In StartupModule: FMyCommands::Register(); bind via CommandList->MapAction(...)
// In ShutdownModule: FMyCommands::Unregister();
```

---

## Data Validation

```cpp
// UEditorValidatorBase — auto-discovered by Editor > Tools > Validate Assets
UCLASS()
class UMyValidator : public UEditorValidatorBase
{
    GENERATED_BODY()
    virtual bool CanValidateAsset_Implementation(const FAssetData& InAssetData, UObject* InObject, FDataValidationContext& InContext) const override
    { return InObject && InObject->IsA<UMyDataAsset>(); }
    virtual EDataValidationResult ValidateLoadedAsset_Implementation(
        const FAssetData& InAssetData, UObject* InAsset, FDataValidationContext& Context) override;
};
// Also runnable via commandlet: UnrealEditor-Cmd -run=DataValidation
```

---

## Common Mistakes

| Mistake | Fix |
|---|---|
| Editor headers in Runtime modules | Move to Editor module; use `#if WITH_EDITOR` for runtime-side editor hooks |
| No `UnregisterCustomClassLayout` in `ShutdownModule` | Always pair register/unregister; crashes Live Coding reload |
| Raw pointer capture in Slate lambdas | Capture as `TWeakPtr`; pin before use |
| `LoadingPhase: Default` for editor extension module | Use `PostEngineInit` for modules registering menus or customizations |
| `UEditorUtilityWidget` referenced from Runtime | Editor-only; will not exist in packaged builds |
| `ForceRefreshDetails()` on every value change | Use only when layout structure changes; use handles/attributes for values |
| `RegisterMode` without `UnregisterMode` | Crashes on plugin reload |

---

## Scripted content operations

`references/content-import-organize.md` covers the content side an agent scripts in the editor
(Epic's `AssetTools` / `TextureTools` / `DataTableTools`, or editor Python): import acceptance
checks for meshes and textures, same-named embedded textures, FBX packs parented to the Legacy
Phong placeholder, OBJ face syntax that crashes the importer, registry lag for copied `.uasset`s,
asset guidelines, batch renames with a dry list, naming audits, dependencies, migration,
redirectors, DataTables and one-batch deletion.

## Verification Checklist

- [ ] 编辑器代码在独立的 Editor 模块里，`.uplugin` / `.Target.cs` 的 `Type` 正确
- [ ] 所有仅编辑器的代码被 `WITH_EDITOR` 或编辑器模块边界隔离 —— **打包 Shipping 不会引用到**
- [ ] 细节面板定制在模块 `StartupModule` 注册、`ShutdownModule` 注销（漏注销会在热重载后崩）
- [ ] `UToolMenus` 扩展用了唯一的 section/entry 名，不与引擎或其他插件冲突
- [ ] 批量资产操作有 `Modify()` + `MarkPackageDirty()`，并显式保存
- [ ] 破坏性批量操作前有确认或 dry-run 路径
- [ ] 编辑器 API 已对 `<ENGINE>` 5.8 源码核实（编辑器 API 在 5.x 内变动频繁）
- [ ] 导入后逐个回读网格（尺寸/轴向/枢轴/碰撞/Nanite）与贴图（数据图 `SRGB=False`+`TC_Masks`）；多个网格文件各进各的子目录，防同名内嵌贴图被跳过
- [ ] 批量改名/删除走一批、先给清单；不在 Python 里循环 `delete_asset`（每次一轮 GC）
- [ ] 用 `references/scenario-*/` 的配方前，其引擎调用已对项目 pin 的引擎核实（上游全部标 UNVERIFIED，`[verify]` 未关）；工具模块从 `<STUDIO>/tools/scenario-unreal/` 导入，没有另抄一份
- [ ] 无头 commandlet 只在**没有**编辑器打开该工程时保存（编辑器持有写锁）；任务成败以本次的 `UE_RESULT` 行判定，不看退出码
- [ ] 脚本导入把导入策略作为参数传进去并回读结果（Interchange 不按对话框记忆、名字来自计划而非导入器）；校验器在资产创建处就跑
- [ ] 用到 `references/quodsoler-5.8/` 里的引擎 API 前，已对项目锁定的引擎版本核实（上游自述已核实，本模板未复核：UNVERIFIED）
- [ ] 每个写入走完编辑骨架：事务 → `Modify` → `PreEditChange` → 写 → `PostEditChange[ChainProperty]` → `MarkPackageDirty` / `MarkBlueprintAs[Structurally]Modified` → 需要时编译 → 保存（`references/monolith-editor-api-map/README.md` §1）—— **只 `Modify` 不标脏 = 改动不进保存**
- [ ] 引用的编辑器 API 已在 pin 的引擎头文件里确认（字典来自 UE 5.7/5.8 编译通过的上游，本仓库未编译）

## Related Skills

- **ue-ui-umg-slate** — Slate widget fundamentals (SNew, TAttribute, FReply, SBox, SHorizontalBox)
- **ue-module-build-system** — Editor module `.Build.cs`, LoadingPhase, `WITH_EDITOR` guards
- **ue-data-assets-tables** — Custom UDataAsset types that need asset editors and type actions
- **ue-cpp-foundations** — UPROPERTY, UFUNCTION, UObject reflection system
