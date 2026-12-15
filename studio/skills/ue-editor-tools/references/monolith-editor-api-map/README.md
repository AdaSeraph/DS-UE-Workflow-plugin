# 编辑器自动化：自然语言需求 → UE C++ 编辑器调用 / Intent → Editor C++ API dictionary

> **Provenance.** Distilled 2026-11-02 from `tumourlove/monolith` 0.24.x @ `4548266` (2026-10-18; MIT,
> © 2026 tumourlove): the action registrations (`Registry.RegisterAction(ns, action, description, handler,
> FParamSchemaBuilder…)`) and handler bodies in `Source/{MonolithBlueprint,MonolithMaterial,MonolithNiagara,
> MonolithAnimation,MonolithCore}/Private/`. The API names, call orders and pitfalls below are read from that
> code and its comments; the per-action evidence tables are `gen-*.md` in this folder
> (`<STUDIO>/tools/ue-ecosystem/monolith_api_map.py`). Record: `<STUDIO>/engine-reference/unreal/ue-knowledge-distillation-merge.md`.
>
> **Engine: names checked against UE 5.8.4.** Every engine class and function named in §1–§6 (133 symbols) was
> looked up in the headers of `AdaSeraph/UnrealEngine5.8` @ `f45729c` (release, `Build.version` 5.8.4) on 2026-11-02:
> all exist there, after one correction (§5 IK row: pelvis bones moved to the Pelvis Motion op controller in 5.6).
> That is a **name check, not a compile**: argument lists and behaviour are Monolith's, which builds on 5.7 and 5.8.
> Below 5.8, or for exact signatures, confirm in the pinned headers (`/learn-engine-api`, `unreal-specialist`).
>
> **In this template.** This is a dictionary for *writing* editor tooling in C++ (an editor module,
> an Editor Utility, a commandlet, an `AICallable` toolset — `/ue-toolset-authoring`). It is **not** an
> instruction to install Monolith: the studio's MCP channels are fixed (`/ue5-mcp`
> `references/mcp-server-landscape.md`, where Monolith is profiled). Content is still editor-owned
> (`directory-structure.md`): code built from this table runs *in* the editor on the user's request.

## 0. How to read this

1. Find the intent in §2–§5 (中文 / English). Each row gives the engine call sequence, the Build.cs module
   that owns it, and the Monolith action whose handler is the working example.
2. Every write goes through the **edit cradle** in §1. Most "it compiled but nothing changed / the asset
   reverted / the editor crashed on save" bugs are a skipped cradle step, not a wrong API.
3. Before writing a call, confirm it in the pinned engine. Then open `gen-<domain>.md`, Grep the action
   name, and read which other engine calls that handler makes — that is the full sequence.

## 1. The edit cradle (every domain) / 通用写入骨架

| Step | Call | Why (from Monolith's comments) |
|---|---|---|
| 1 | `FScopedTransaction Tx(LOCTEXT(...))` or `GEditor->BeginTransaction(...)` / `EndTransaction()` | Undo. With Begin/End, **every early-return error path must end the transaction first** (MonolithAbpWriteActions). `Tx.Cancel()` when an import fails |
| 2 | `Obj->Modify()` | Records the object into the transaction. **Undo only** — does not mark for save |
| 3 | `Obj->PreEditChange(Prop or nullptr)` | Pairs with step 5; materials need it for a recompile |
| 4 | mutate: `Prop->ImportText_Direct(Str, ValuePtr, Owner, PPF_None)`, `SetPropertyValue_InContainer`, a library call | `ImportText_Direct` returns `nullptr` on a rejected string — check it; struct syntax is `(X=1.0,Y=2.0,Z=3.0)`, enums by name |
| 5 | `Obj->PostEditChange()` / `PostEditChangeProperty(FPropertyChangedEvent)` / `PostEditChangeChainProperty(FPropertyChangedChainEvent)` | Fires editor refresh, recompiles. For nested instanced sub-objects fire the **chain** event for each nested object property, or override tracking misses inner `TObjectPtr`s (Monolith's `FireFullCradle`) |
| 6 | `Obj->MarkPackageDirty()` — or for Blueprints `FBlueprintEditorUtils::MarkBlueprintAsModified(BP)` (values) / `MarkBlueprintAsStructurallyModified(BP)` (variables, nodes, graphs, components) | "`Modify()` alone only handles undo — `MarkPackageDirty()` is what flags the asset for save" (MonolithNiagaraActions) |
| 7 | compile when the asset type needs it: `FKismetEditorUtilities::CompileBlueprint`, `UMaterialEditingLibrary::RecompileMaterial`, `UNiagaraSystem::RequestCompile(false)`, `FStructureEditorUtils::CompileStructure` | |
| 8 | save: `UEditorAssetLibrary::SaveLoadedAsset(Obj)` (EditorScriptingUtilities) or `UPackage::SavePackage(Pkg, Obj, *Filename, FSavePackageArgs)` with `Args.Error = GWarn` | "GError (the default) is fatal on a failed save"; `Filename = FPackageName::LongPackageNameToFilename(Path, FPackageName::GetAssetPackageExtension())` |

**Creating a new asset** (§2–§5 "create" rows build on this):

```cpp
// path must be a clean long package name: "//Game/..." asserts inside CreatePackage
if (!FPackageName::IsValidLongPackageName(PackagePath)) { /* refuse */ }
UPackage* Pkg = CreatePackage(*PackagePath);
UMyAsset* Asset = NewObject<UMyAsset>(Pkg, FName(*AssetName), RF_Public | RF_Standalone | RF_Transactional);
FAssetRegistryModule::AssetCreated(Asset);   // AssetRegistry; without it the Content Browser does not see it
Pkg->MarkPackageDirty();
// then the type's init (PreEditChange/PostEditChange, factory InitializeSystem, CreateBlueprint ...) and save
```

`UEditorAssetLibrary::DoesAssetExist` is an Asset Registry query only. Monolith's material path calls
`Pkg->FullyLoad()` after `CreatePackage` so an unindexed `.uasset` on disk is merged rather than clobbered;
its Blueprint path deliberately does **not**, because `FullyLoad` on an in-memory hit can pull stale
`RF_Transient` flags into the package and the next save writes a partial file. Pick per asset type and test
the "asset already on disk but not in the registry" case.

## 2. Blueprint / 蓝图

Modules: `UnrealEd`, `Kismet`, `KismetCompiler`, `BlueprintGraph` (all `UK2Node_*`), `EditorScriptingUtilities`,
`BlueprintEditorLibrary` (plugin), `SubobjectDataInterface` (components). Evidence: `gen-blueprint.md`.

| 需求 / Intent | Engine calls (in order) | Monolith action |
|---|---|---|
| 新建蓝图类 / create a Blueprint of class X | `CreatePackage` → `FKismetEditorUtilities::CreateBlueprint(Parent, Pkg, Name, BPTYPE_Normal, UBlueprint::StaticClass(), UBlueprintGeneratedClass::StaticClass())` → save. **It already compiles synchronously** — a second compile triggers a redundant reinstance that can leak `RF_Transient` onto the generated class | `create_blueprint` |
| 改父类 / reparent | `UBlueprintEditorLibrary::ReparentBlueprint(BP, NewParent)` → compile | `reparent_blueprint` |
| 加成员变量 / add a variable | build `FEdGraphPinType` → `FBlueprintEditorUtils::AddMemberVariable(BP, Name, PinType, DefaultStr)`; category `SetBlueprintVariableCategory`; remove `RemoveMemberVariable`; unique name `FindUniqueKismetName` | `add_variable` |
| 加函数 / 宏 / 事件图 / add function, macro, event graph | `FBlueprintEditorUtils::CreateNewGraph(BP, Name, UEdGraph::StaticClass(), UEdGraphSchema_K2::StaticClass())` → `AddFunctionGraph` / `AddMacroGraph` / `BP->UbergraphPages.Add`; rename `RenameGraph`; delete `RemoveGraph` | `add_function`, `add_macro`, `add_event_graph` |
| 覆写父类函数 / override a parent event | `FBlueprintEditorUtils::GetFunctionGuidFromClassByFieldName` + `CreateNewGraph` + `AddFunctionGraph` (value-returning) or a `UK2Node_Event` with `EventReference` (void) | `override_parent_function` |
| 放节点 / place a node | `NewObject<UK2Node_X>(Graph)` → set its reference (`FunctionReference.SetSelfMember/SetExternalMember` or `SetFromFunction(UFunction*)`, `VariableReference.SetSelfMember`) → `NodePosX/Y` → `Graph->AddNode(Node, /*bUserAction*/true, /*bSelect*/false)` → `CreateNewGuid()` → `PostPlacedNewNode()` → `AllocateDefaultPins()` → `MarkBlueprintAsStructurallyModified`. Functions whose metadata needs a specialised node class (array params, DataTable row, commutative binary op) must be created as that subclass | `add_node` |
| 连线 / connect pins | `Graph->GetSchema()->TryCreateConnection(PinA, PinB)` (returns false with no error text — report it) — not `PinA->MakeLinkTo`, which skips type checks and conversion nodes | `connect_pins` |
| 断线 / 删节点 | `Pin->BreakLinkTo` / `BreakAllPinLinks`; `FBlueprintEditorUtils::RemoveNode(BP, Node)` | `disconnect_pins`, `remove_node` |
| 节点改了签名后刷新 / refresh stale nodes | `Node->ReconstructNode()`; whole BP `FBlueprintEditorUtils::RefreshAllNodes(BP)` | `resolve_node` |
| 实现接口 / implement an interface | `FBlueprintEditorUtils::ImplementNewInterface(BP, InterfaceClassPath)` → compile. Takes an `FTopLevelAssetPath` (`InterfaceClass->GetClassPathName()`), not the deprecated `FName` overload | `implement_interface` |
| 加组件 / add a component | `BP->SimpleConstructionScript->CreateNode(ComponentClass, Name)` → `AddNode` (root) or `ParentNode->AddChildNode` → structurally modified; remove `RemoveNodeAndPromoteChildren`; inherited native components are on the parent CDO, not in the SCS | `add_component` |
| 改默认值 (CDO) / set a default | `BP->GeneratedClass->GetDefaultObject()` → `FindPropertyByName` → cradle (§1) with `ImportText_Direct` → `MarkBlueprintAsModified` | `set_cdo_property`, `set_property_at_path` |
| 编译并取错误 / compile and read errors | `FKismetEditorUtilities::CompileBlueprint(BP, EBlueprintCompileOptions::None, &Results)` with an `FCompilerResultsLog`; read `Results.Messages`; status `BP->Status` | `compile_blueprint` |
| 用户结构体 / user-defined struct | `FStructureEditorUtils::CreateUserDefinedStruct` / `AddVariable` / `RenameVariable` / `ChangeVariableType` / `ChangeVariableDefaultValue` / `RemoveVariable`; fields by `GetVarDesc`; ends with `CompileStructure` — dependents recompile | `create_user_defined_struct`, `add_struct_field` |
| 数据表行 / DataTable rows | `FDataTableEditorUtils::RenameRow` / `RemoveRow` / `DuplicateRow`, writes bracketed by `BroadcastPreChange` / `BroadcastPostChange(Table, EDataTableChangeInfo::RowList)` | `set_data_table_rows` |
| 曲线表 / CurveTable keys | `FCurveTableEditorUtils::BroadcastPreChange` / `BroadcastPostChange` around the key edit | `set_curve_table_keys` |
| 判断蓝图性质 | `FBlueprintEditorUtils::IsDataOnlyBlueprint`, `IsActorBased`, `FindUserConstructionScript`, `UBlueprint::GetBlueprintHierarchyFromClass` | `get_blueprint_info` |

## 3. Material / 材质

Modules: `MaterialEditor` (`UMaterialEditingLibrary`), `UnrealEd`, `AssetTools`, `RenderCore`/`RHI` (previews),
`EditorScriptingUtilities`. Evidence: `gen-material.md`.

| 需求 / Intent | Engine calls | Monolith action |
|---|---|---|
| 新建材质 / create a material | §1 create with `NewObject<UMaterial>` → set `MaterialDomain`, `BlendMode`, shading model, `TwoSided` → `PreEditChange(nullptr)` + `PostEditChange()` (first compile) → save | `create_material` |
| 设着色模型 / set the shading model | `UMaterial::SetShadingModel` asserts for `MSM_FromMaterialExpression` (it is above `MSM_NUM`); when switching *away* from it, write the raw byte property first so the internal `ensure` sees a valid value, then `RebuildShadingModelField` | `set_material_property` |
| 加节点 / add an expression | `UMaterialEditingLibrary::CreateMaterialExpression(Mat, UMaterialExpressionX::StaticClass(), X, Y)`; in a function `CreateMaterialExpressionInFunction` | `build_material_graph` |
| 连节点 / connect two expressions | `UMaterialEditingLibrary::ConnectMaterialExpressions(From, OutName, To, InName)` | `connect_expressions` |
| 连到材质输出 / wire to Base Color, Emissive… | `UMaterialEditingLibrary::ConnectMaterialProperty(Expr, OutName, MP_BaseColor)` — **then clear `UseConstant` on that input** (`Mat->GetEditorOnlyData()->EmissiveColor.UseConstant = 0` …): a never-wired output keeps `UseConstant=1` and the compiler emits the constant even though an expression is connected; only the editor's root-node link clears it | `connect_expressions` |
| 删 / 复制节点 | `DeleteMaterialExpression`, `DuplicateMaterialExpression` (function variants `…InFunction`) | `delete_expression` |
| 改节点属性 / set an expression property | `FindPropertyByName` → `ImportText_Direct` on the expression → `PostEditChange` | `set_expression_property` |
| 自定义 HLSL 节点 | `CreateMaterialExpression(Mat, UMaterialExpressionCustom::StaticClass())`, then `Code`, `Inputs`, `OutputType`, `AdditionalOutputs` | `create_custom_hlsl_node` |
| 用途标记 / usage flags (skeletal mesh, Niagara…) | `UMaterialEditingLibrary::SetMaterialUsage(Mat, MATUSAGE_X, bNeedsRecompile)` | `set_material_property` |
| 重编译与统计 / recompile, stats | `RecompileMaterial(Mat)`; `GetStatistics(Mat)` (instructions, samplers); `LayoutMaterialExpressions` | `recompile_material` |
| 材质实例 / instance + parameters | §1 create `UMaterialInstanceConstant` → `SetParentEditorOnly(Parent)` → `SetScalarParameterValueEditorOnly` / `SetVectorParameterValueEditorOnly` / `SetTextureParameterValueEditorOnly` / `SetStaticSwitchParameterValueEditorOnly` → `UMaterialEditingLibrary::UpdateMaterialInstance(MIC)` | `create_material_instance`, `set_instance_parameter` |
| 清空实例参数 | `UMaterialEditingLibrary::ClearAllMaterialInstanceParameters(MIC)` — clears scalar/vector/texture only; **static switches must be cleared by hand** via `GetStaticParameterValues` → edit `bOverride` → write back | `clear_instance_parameter` |
| 材质函数 | `UpdateMaterialFunction`, `LayoutMaterialFunctionExpressions`, `RenameMaterialFunctionParameterGroup` | `build_function_graph` |
| 预览图 / thumbnail to PNG | render → `FImageUtils::CompressImage` → `FFileHelper::SaveArrayToFile` | `render_preview` |

## 4. Niagara / 粒子

Modules: `Niagara`, `NiagaraCore`, `NiagaraEditor` (stack and graph utilities), `NiagaraShader`, `UnrealEd`.
Evidence: `gen-niagara.md`.

| 需求 / Intent | Engine calls | Monolith action |
|---|---|---|
| 新建系统 / create a system | §1 create `NewObject<UNiagaraSystem>` → `UNiagaraSystemFactoryNew::InitializeSystem(System, true)` → save | `create_system` |
| 加发射器 / add an emitter | `FNiagaraEditorUtilities::AddEmitterToSystem(System, Emitter, Emitter.GetExposedVersion().VersionGuid)` — the full path (`AddEmitterHandle` + `RebuildEmitterNodes` + overview sync); `AddEmitterHandle` alone leaves "Data missing, please force a recompile". Refuse an emitter with no versions (`GetAllAvailableVersions().Num()==0`, out-of-bounds in `AddEmitterHandle`). An emitter owned by another system: `DuplicateWithoutMerging(GetTransientPackage())` first, or the foreign parent chain crashes on save. Then `CreateNewGuid()` on every node of the new emitter's graph (same template added twice → duplicate GUIDs → module lookups hit the wrong emitter), `NotifyGraphChanged`, verify the handle count grew (it can fail silently) | `add_emitter` |
| 遍历发射器 | `System->GetEmitterHandles()` → `Handle.GetEmitterData()` (`FVersionedNiagaraEmitterData`) / `GetInstance()`; renderers `EmitterData->GetRenderers()` | `list_emitters`, `get_emitter_summary` |
| 加模块 / add a module to a stack | `FNiagaraStackGraphUtilities::AddScriptModuleToStack(ModuleScript, OutputNode, Index)`; order `GetOrderedModuleNodes`; enable `SetModuleIsEnabled` | `add_module` |
| 读模块输入 / list module inputs | `FNiagaraStackGraphUtilities::GetStackFunctionInputs(ModuleNode, Inputs, Resolver, ENiagaraGetStackFunctionInputPinsOptions::ModuleInputsOnly, false)`; static switches `GetStackFunctionStaticSwitchPins`. CustomHlsl modules return nothing here — read the function-call node's typed input pins (`UEdGraphSchema_Niagara::PinToTypeDefinition`, skip the ParameterMap pin) | `get_module_inputs` |
| 设模块输入值 / set a module input | `FNiagaraParameterHandle::CreateAliasedModuleParameterHandle(...)` → `FNiagaraStackGraphUtilities::GetOrCreateStackFunctionInputOverridePin(...)` (5-param form on 5.7+) → `BreakAllPinLinks()` (else the literal is ignored) → set `DefaultValue` → `System->RequestCompile(false)`. Normalise a JSON-string value to an object first, or the raw text lands on the pin and parses as zero | `set_module_input_value` |
| 输入绑到参数 / 动态输入 / 数据接口 | `SetLinkedParameterValueForFunctionInput`, `SetDynamicInputForFunctionInput`, `SetDataInterfaceValueForFunctionInput` | `set_module_input_binding` |
| 用户参数 / user parameters | `System->GetExposedParameters()` (`FNiagaraUserRedirectionParameterStore`) → `AddParameter` / `RemoveParameter` / `SetParameterValue`; types `FNiagaraTypeDefinition::GetFloatDef()`, `GetVec3Def()`, `GetColorDef()`, `GetPositionDef()` … | `add_user_parameter` |
| 编译 | `System->RequestCompile(false)`; per emitter `UNiagaraSystem::RequestCompileForEmitter` | `request_compile` |
| 遍历数据接口 | `FNiagaraDataInterfaceUtilities::ForEachDataInterface` | `list_system_data_interfaces` |

## 5. Animation / 动画

Modules: `AnimGraph` (`UAnimGraphNode_*`, state-machine schema), `AnimGraphRuntime`, `AnimationBlueprintLibrary`
(an engine editor module, `Engine/Source/Editor/`, not a plugin), `AnimationModifiers`, `IKRig` / `IKRigEditor`, `PoseSearch` / `PoseSearchEditor`, `Chooser`,
`ControlRig` / `ControlRigDeveloper`, `BlueprintGraph`, `UnrealEd`. Evidence: `gen-animation.md`.

| 需求 / Intent | Engine calls | Monolith action |
|---|---|---|
| 加动画通知 / add a notify | `Seq->Modify()` → `UAnimationBlueprintLibrary::AddAnimationNotifyEventObject(Seq, Time, NewObject<UAnimNotify_X>(Seq), TrackName)` (state: `AddAnimationNotifyStateEventObject(Seq, Time, Duration, …)`) → `Seq->RefreshCacheData()` → `MarkPackageDirty`. Check `0 ≤ Time ≤ GetPlayLength()`. Track `AddAnimationNotifyTrack` | `add_notify`, `add_notify_state` |
| 曲线 / 骨骼轨道 / curves and bone tracks | `IAnimationDataController& C = Seq->GetController();` `C.OpenBracket(Text)` … `AddCurve` / `SetCurveKeys` / `RemoveCurve` / `AddBoneCurve` / `SetBoneTrackKeys` / `SetFrameRate` / `SetNumberOfFrames` … `C.CloseBracket()`; check `UAnimationBlueprintLibrary::DoesCurveExist` | `add_curve`, `set_bone_track_keys` |
| 状态机 / add a state machine | `FEdGraphSchemaAction_NewStateNode::SpawnNodeFromTemplate<UAnimGraphNode_StateMachine>(AnimGraph, NewObject<…>(AnimGraph), Pos, false)` → rename the auto-created `EditorStateMachineGraph` with `FBlueprintEditorUtils::RenameGraphWithSuggestion(Graph, FNameValidatorFactory::MakeValidator(Node), Name)` (the node title comes from it) → structurally modified → compile | `create_state_machine`, `build_state_machine` |
| 状态 / 转换 | `UAnimStateNode` / `UAnimStateTransitionNode` in the state-machine graph; transition rule result `UAnimGraphNode_TransitionResult`; read `GetStateName`, `GetPreviousState` | `add_state_to_machine`, `add_transition`, `set_anim_entry_state` |
| 放动画图节点 / place an AnimGraph node | template path (schema action) for most classes; **`FGraphNodeCreator<UAnimGraphNode_Base>`** for classes that own a `BoundGraph` (BlendStack family, LinkedAnimLayer) — they assert under the template path, and a duplicated node already carries a `BoundGraph` so `PostPlacedNewNode` asserts | `add_anim_graph_node` |
| 连姿势引脚 | `Schema->TryCreateConnection`; pose pins checked with `UAnimationGraphSchema::IsPosePin(Pin->PinType)` | `connect_anim_graph_pins` |
| 槽节点 / slot | a slot with no name silently passes the pose through — refuse empty names; validate against the skeleton's slot groups | `add_slot_node` |
| 分层混合 / layered blend per bone | `LayerSetup` is an edit-fixed-size array kept in step with `BlendPoses`: grow the pins first (`AddPinToBlendByFilter`, which calls `Node.AddPose`), **then** write each layer's `BranchFilters` (`FBranchFilter{BoneName, BlendDepth}`) | `set_layered_blend_bones` |
| 线程安全函数 / thread-safe update | `FBlueprintEditorUtils::HasFunctionBlueprintThreadSafeMetaData`; function graph flagged `BlueprintThreadSafe` (see `/ue-gasp-cpp-performance`) | `bind_threadsafe_update_function` |
| IK 重定向 / IK Rig, retargeter | `UIKRigController::GetController(IKRig)` / `UIKRetargeterController::GetController(Retargeter)` → `GetGlobalSettings`/`SetGlobalSettings`, `GetRetargetOpByIndex`, `GetOpController` (per-op controllers), `ResetRetargetPose`, `SnapBoneToGround`, `SetRotationOffsetForRetargetPoseBone`. **Pelvis bones are on the Pelvis Motion op's controller** — `UIKRetargetPelvisMotionController::SetSourcePelvisBone` / `SetTargetPelvisBone` (`Retargeter/RetargetOps/PelvisMotionOp.h`); the retargeter controller only has `GetPelvisBone(ERetargetSourceOrTarget)`, and `GetRootSettings`/`SetRootSettings` are deprecated since 5.6 | `create_ik_retargeter`, `set_retarget_chain_settings`, `align_retarget_pose` |
| Motion Matching 数据库 | edit the `UPoseSearchDatabase` → `FAsyncPoseSearchDatabasesManagement::RequestAsyncBuildIndex(DB, …)` (index builds async) | `create_pose_search_database`, `add_database_sequence` |
| 动画修改器 | `UAnimationModifiersAssetUserData::AddAnimationModifierOfClass` | `apply_anim_modifier` |
| 编译动画蓝图 | `FKismetEditorUtilities::CompileBlueprint(AnimBP)`; root ABP `UAnimBlueprint::FindRootAnimBlueprint`. Every ABP write action compiles at its end | `set_state_animation`, `connect_anim_graph_pins` |

## 6. Reflection writes and reads (shared) / 反射读写层

How Monolith writes any `UPROPERTY` from JSON (`MonolithCore` `FMonolithReflectionWalker`) — the patterns,
restated in `reflection-layer.md` in this folder.

## 7. Action names in this table

Action names in the last column are Monolith's, given as evidence (find them in `gen-*.md`). A few rows
name the closest action where several share a handler. Exact param schemas: `gen-*.md` Params column, or
Monolith's `Docs/API_REFERENCE.md` upstream.
