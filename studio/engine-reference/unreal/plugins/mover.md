# Mover — 引擎参考快照

> **Version span:** source-verified on the 5.8 branch; the Mover plugin is Experimental and its API moves between versions (see `../deprecated-apis.md` § Movement). Apply to a project pinned to another version only after
> re-checking with `/learn-engine-api learn <ENGINE> <plugin>` (`../VERSION.md` § How to read this reference).

**Plugin root**: `Engine/Plugins/Experimental/Mover`
**同族插件**：`MoverExamples`（官方角色范例，本篇的 canonical 用例来自这里）、`MoverAnimNext`、
`MoverIntegrations`、`MoverTests`、`ChaosMover`（物理版）

**头文件地图**（`Source/Mover/Public/`）：

```
顶层:  MoverComponent.h  MoverTypes.h  MoverSimulationTypes.h  MoverDataModelTypes.h
       MovementMode.h  MovementModeTransition.h  MovementModifier.h
       LayeredMove.h（旧式结构体系统）  LayeredMoveBase.h（新式 Blueprintable 系统） LayeredMoveGroup.h
       MoverPoseSearchTrajectoryPredictor.h  ← Mover↔PoseSearch 官方桥接
       InstantMovementEffect.h  InputContainerStruct.h  MoverSimulation.h
MoveLibrary/    FloorQueryUtils.h  MovementUtilsTypes.h  MovementRecord.h  RollbackBlackboardWrappers.h
DefaultMovementSet/
  CharacterMoverComponent.h  CharacterMoverSimulationTypes.h  MoverMontageSimulationTypes.h
  Modes/       AsyncFallingMode.h AsyncFlyingMode.h AsyncNavWalkingMode.h AsyncWalkingMode.h
               FallingMode.h FlyingMode.h NavWalkingMode.h SimpleFlyingMode.h
               SimpleSpringWalkingMode.h SimpleWalkingMode.h SmoothWalkingMode.h SwimmingMode.h WalkingMode.h
  LayeredMoves/ AnimRootMotionLayeredMove.h AnimRootMotionWarpingTypes.h BasicLayeredMoves.h
                LaunchMove.h MontageStateProvider.h MultiJumpLayeredMove.h RootMotionAttributeLayeredMove.h
  MovementModifiers/  StanceModifier.h
  Settings/    CommonLegacyMovementSettings.h  StanceSettings.h
  InstantMovementEffects/  BasicInstantMovementEffects.h
```

---

## 已核实 [V]

### 三段状态的真实字段（此前只知道字段名，现在有完整定义）

```cpp
// MoverSimulationTypes.h:189-221
struct FMoverInputCmdContext {
    FMoverDataCollection InputCollection;
};

// MoverSimulationTypes.h:228-317
struct FMoverSyncState {
    FName                       MovementMode;           // 上一帧结束所在的模式，也是下一帧的起始模式
    FLayeredMoveGroup           LayeredMoves;            // 旧式 layered move
    FLayeredMoveInstanceGroup   LayeredMoveInstances;    // 新式 ULayeredMoveLogic 实例
    FMovementModifierGroup      MovementModifiers;
    FMoverDataCollection        SyncStateCollection;
};

// MoverSimulationTypes.h:357-387
struct FMoverAuxStateContext {
    FMoverDataCollection AuxStateCollection;
};

// MoverSimulationTypes.h:394-413
struct FMoverTickStartData {
    FMoverInputCmdContext InputCmd;
    FMoverSyncState        SyncState;
    FMoverAuxStateContext  AuxState;
};

// MoverTypes.h:149-196
struct FMoverTimeStep {
    int32  ServerFrame = INDEX_NONE;
    double BaseSimTimeMs = -1.0;
    float  StepMs = 1.0;
    uint8  bIsResimulating : 1;      // 本帧是否在基于历史输入重放
    uint8  bIsFirstResimFrame : 1;   // 若正在重放，是否为回滚后第一帧
};
```

### ⚠️ 修正：`UBaseMovementModeTransition::Evaluate` 的真实签名

之前从 GASP 5.7 资产的 Name 表反推出「`Evaluate(MoverTickStartData, MoverTimeStep)` 两个参数」。
**5.8 源码显示只有一个参数**：

```cpp
// MovementModeTransition.h:64-65
UFUNCTION(BlueprintNativeEvent, Category = MovementModeTransition)
FTransitionEvalResult Evaluate(const FSimulationTickParams& Params) const;

// MoverSimulationTypes.h:477-506
struct FSimulationTickParams {
    FMoverSimContext           SimContext;
    FMovingComponentSet        MovingComps;
    TObjectPtr<UMoverBlackboard> SimBlackboard;   // 见下方「旧式」说明
    FMoverTickStartData        StartState;         // InputCmd/SyncState/AuxState 都在这里面
    FMoverTimeStep             TimeStep;
    FProposedMove              ProposedMove;
};

// FTransitionEvalResult 本体极简 —— 只有一个字段
struct FTransitionEvalResult {
    FName NextMode = NAME_None;               // NAME_None = 不转移
    static const FTransitionEvalResult NoTransition;
};
```

> **不是引擎版本变了，是我之前的读法有偏差。** 蓝图里对一个结构体参数做「Split Struct Pin」，
> 展开后在图节点上显示的效果，与「函数本来就有多个参数」在 uasset 的 Name 表里**长得完全一样**——
> 两者都会留下 `StartState` `TimeStep` 这些字段名。**从二进制反推不出「这是几个参数」**，
> 只能反推出「这些字段名存在」。已把这条能力边界写回 `ue-uasset-forensics`。

**同一份数据在 `UBaseMovementMode::GenerateMove` 上确实是分开的参数**（对比确认）：

```cpp
// MovementMode.h:59-60 —— 注意这个函数是【离散参数】，不是 wrapped struct
UFUNCTION(BlueprintNativeEvent, meta = (DisplayName = "Generate Move", ForceAsFunction))
void GenerateMove(const FMoverSimContext& SimContext, const FMoverTickStartData& StartState,
                   const FMoverTimeStep& TimeStep, UPARAM(ref) FProposedMove& OutProposedMove) const;

// MovementMode.h:62-63 —— 但 SimulationTick 又是 wrapped 的
UFUNCTION(BlueprintNativeEvent, meta = (DisplayName = "Simulation Tick", ForceAsFunction))
void SimulationTick(const FSimulationTickParams& Params, UPARAM(ref) FMoverTickEndData& OutputState);
```

即：**MovementMode 的移动生成函数（`GenerateMove`）用离散参数；Transition 的求值函数
（`Evaluate`）和 `SimulationTick` 用打包的 `FSimulationTickParams`。** 两者不是同一套约定。

### `FProposedMove` / `EMoveMixMode` 全字段

```cpp
// MovementUtilsTypes.h:34-68
struct FProposedMove {
    FName    PreferredMode = NAME_None;   // 若来自 layered move，只在起始时生效一次，不持续
    FVector  DirectionIntent = FVector::ZeroVector;      // 每轴 [-1,1]，仅 bHasDirIntent 时有效
    FVector  LinearVelocity = FVector::ZeroVector;       // 单位/秒，世界空间
    FVector  AngularVelocityDegrees = FVector::ZeroVector;
    uint8    bHasDirIntent : 1;
    EMoveMixMode MixMode = EMoveMixMode::AdditiveVelocity;
};

enum class EMoveMixMode : uint8 {
    AdditiveVelocity = 0,                    // 与其他来源相加
    OverrideVelocity = 1,                    // 覆盖其他来源的速度
    OverrideAll = 2,                         // 覆盖全部参数
    OverrideAllExceptVerticalVelocity = 3,   // 覆盖除竖直速度外的全部（常用于下落态）
};
```

### `UBaseMovementMode` / `UBaseMovementModeTransition` 完整基类面

```cpp
// MovementMode.h:39-144  UCLASS(MinimalAPI, Abstract, Blueprintable, BlueprintType, EditInlineNew, DefaultToInstanced)
class UBaseMovementMode : public UObject {
    virtual void OnRegistered(FName ModeName, const FMoverSimContext&);
    virtual void OnUnregistered(const FMoverSimContext&);
    virtual void Activate(const FMoverEventContext&, FName PrevModeName, const FMoverSimContext&,
                           const FMoverTickStartData&, FMoverSyncState* OutSyncState, FMoverAuxStateContext* OutAuxState);
    virtual void Deactivate(const FMoverEventContext&, FName NextModeName, const FMoverSimContext&);
    virtual void Activate_External(const FMoverEventContext&);    // 游戏线程侧，sync state 落地后
    virtual void Deactivate_External(const FMoverEventContext&);
    UFUNCTION(BlueprintNativeEvent) void GenerateMove(...) const;      // 见上
    UFUNCTION(BlueprintNativeEvent) void SimulationTick(...);          // 见上
    UMoverComponent* K2_GetMoverComponent() const;
    bool HasGameplayTag(FGameplayTag, bool bExactMatch) const;
    void GetGameplayTags(FGameplayTagContainer&) const;

    UPROPERTY TArray<TSubclassOf<UObject>> SharedSettingsClasses;      // 必须实现 IMovementSettingsInterface
    UPROPERTY TArray<TObjectPtr<UBaseMovementModeTransition>> Transitions;  // 按顺序求值，第一个成功即停
    UPROPERTY FGameplayTagContainer GameplayTags;
    UPROPERTY bool bSupportsAsync = false;   // GenerateMove/SimulationTick 能否在 worker 线程跑
};

// MovementModeTransition.h:38-106  UCLASS(MinimalAPI, Abstract, Blueprintable, BlueprintType, EditInlineNew, DefaultToInstanced)
class UBaseMovementModeTransition : public UObject {
    UFUNCTION(BlueprintNativeEvent) FTransitionEvalResult Evaluate(const FSimulationTickParams&) const;
    UFUNCTION(BlueprintNativeEvent) void Trigger(const FSimulationTickParams&);
    UMoverComponent* K2_GetMoverComponent() const;

    UPROPERTY TArray<TSubclassOf<UObject>> SharedSettingsClasses;
    UPROPERTY uint8 bAllowModeReentry : 1 = 0;   // 转移目标 == 当前模式时是否仍重入
    UPROPERTY uint8 bFirstSubStepOnly : 1 = 0;   // 只在本次 update 的第一个子步生效
    UPROPERTY uint8 bSupportsAsync : 1 = 0;
};
```

> **5.6 起的重命名（当前仍在代码里但已 `UE_DEPRECATED`，编译期报警）**：
> `OnActivate/OnDeactivate` → `Activate/Deactivate`；
> `OnGenerateMove` → `GenerateMove_Implementation`；
> `OnSimulationTick` → `SimulationTick_Implementation`；
> `OnEvaluate` → `Evaluate_Implementation`；`OnTrigger` → `Trigger_Implementation`。
> 若从旧教程抄代码，八成会先撞上这些废弃警告。

### `UMoverComponent` 的读取面 —— 这就是「PostSim」

之前用 GASP 资产里的 `CacheInputsFromMover` 蓝图函数名描述过「读回仿真实际值」这个机制，
但没有对应的引擎 API。现在确认了，就是这几个查询函数（均 `BlueprintPure`，`MoverComponent.h:524-596`）：

```cpp
FVector  GetVelocity() const override;                 // 覆写 IMovementInterface
FVector  GetMovementIntent() const;
FRotator GetTargetOrientation() const;
FName    GetMovementModeName() const;
FName    GetNextMovementModeName() const;               // 若已排队切换，返回目标模式名
const UBaseMovementMode* GetMovementMode() const;
const FMoverSyncState&        GetSyncState() const;      // ← PostSim 状态
const FMoverInputCmdContext&  GetLastInputCmd() const;   // ← PostSim 输入（非本帧请求，是仿真实际用的）
const FMoverTimeStep&         GetLastTimeStep() const;
bool  TryGetFloorCheckHitResult(FHitResult& OutHitResult) const;   // [V] 与 GASP 提取的名字完全一致
const UMoverBlackboard* GetSimBlackboard() const;
UMoverBlackboard*        GetSimBlackboard_Mutable() const;
TArray<FTrajectorySampleInfo> GetPredictedTrajectory(FMoverPredictTrajectoryParams);  // 5.5 起替代 GetFutureTrajectory
```

`GetSyncState()` / `GetLastInputCmd()` / `GetLastTimeStep()` 就是动画层应该读的入口——
**不是自己在 PreSim 阶段缓存一份「我请求了什么」，而是问组件「仿真实际用了什么」。**
两者在客户端预测被服务器纠正时会不同，这正是「动画永不与仿真分歧」的字面实现。

`FSimulationTickParams.SimBlackboard` 的注释原文标注 *"Blackboard (old style, soon to be removed)"*——
**新代码应该用 `UMoverComponent::GetSimBlackboard()`，不要依赖 `FSimulationTickParams` 里那份。**

### 模式注册是原生的 `FName` 键值系统，不需要项目自建映射表来注册

```cpp
// MoverComponent.h:412-426
void QueueNextMode(FName DesiredModeName, bool bShouldReenter = false);
UBaseMovementMode* AddMovementModeFromClass(FName ModeName, TSubclassOf<UBaseMovementMode> MovementMode);
bool AddMovementModeFromObject(FName ModeName, UBaseMovementMode* MovementMode);
bool RemoveMovementMode(FName ModeName);
UBaseMovementMode* FindMovementModeByName(FName ModeName) const;

// MoverSimulationTypes.h:25-31 —— 引擎自带的默认模式名（GASP 的 Walking/Falling 复用了这两个）
namespace DefaultModeNames { extern const FName Walking, Falling, Flying, Swimming; }
```

> 引擎原生只提供 `Walking / Falling / Flying / Swimming` 四个默认模式名。
> **GASP 的 `Sliding` / `Traversing` 是项目自建的模式**，用 `AddMovementModeFromClass(TEXT("Sliding"), ...)`
> 注册进去的，机制上和引擎默认模式完全对等——不存在「自定义模式低人一等」的限制。
> `ue-gasp-mover-pipeline` 里说的「MovementModeMap 是必须自己建的翻译层」结论**依然成立**，
> 但现在明确了它翻译的是**项目的 `E_MovementMode` 枚举 ↔ 这层原生 FName**，
> 不是给引擎的模式注册机制打补丁。

### `FCharacterDefaultInputs` 全字段 + 一个此前不知道的字段

```cpp
// MoverDataModelTypes.h:34-131
struct FCharacterDefaultInputs : public FMoverDataStructBase {
    EMoveInputType MoveInputType;     // protected，用 SetMoveInput 设置
    FVector        MoveInput;         // protected，同上
    FVector        OrientationIntent;             // 朝向意图，零向量=不改朝向
    FRotator       ControlRotation;                // 玩家相机朝向，通常来自摄像机
    FName          SuggestedMovementMode;          // ★ 见下
    bool           bUsingMovementBase;
    TObjectPtr<UPrimitiveComponent> MovementBase;
    FName          MovementBaseBoneName;
    bool           bIsJumpJustPressed;
    bool           bIsJumpPressed;

    void SetMoveInput(EMoveInputType, const FVector&);
    FVector GetMoveInput_WorldSpace() const;
    FVector GetOrientationIntentDir_WorldSpace() const;
};

enum class EMoveInputType : uint8 { Invalid, DirectionalIntent, Velocity, None };
```

> **★ `SuggestedMovementMode`（新发现）**：注释原文 *"Used to force the Mover actor into a
> different movement mode"*。这可能就是 GASP 的 `MovementModeMap` 最终要写入的地方——
> Pawn 把项目枚举翻译成 FName 后，**直接把 FName 塞进这个字段**，而不必调用
> `QueueNextMode`。两条路径都能切模式，但 `SuggestedMovementMode` 是**输入数据**（进
> `InputCollection`，会被复制/重放），`QueueNextMode` 是**组件方法调用**（立即执行）——
> 按 §「分层判据」，涉及重放正确性时应优先选前者。这一条尚未在 GASP 资产里找到实际取证，
> 标记为**待验证**：下次开编辑器时确认 GASP 走的是哪一条。

### `FMoverDataCollection` 与 `K2_GetDataFromCollection` —— 与 GASP 提取完全吻合

```cpp
// MoverTypes.h:278-425
struct FMoverDataCollection {
    template<typename T> T* FindMutableDataByType() const;
    template<typename T> const T* FindDataByType() const;
    template<typename T> T& FindOrAddMutableDataByType();              // ← 官方 canonical 用法，见下方 C++ 范例
    template<typename T> T& FindOrAddMutableDataByType(bool& bOutAdded);
    void AddOrOverwriteData(TSharedPtr<FMoverDataStructBase>);
    bool RemoveDataByType(const UScriptStruct*);
    const TArray<TSharedPtr<FMoverDataStructBase>>& GetDataArray() const;
};

// MoverTypes.h:476-505  蓝图访问口 —— 与 GASP 资产提取的 K2_GetDataFromCollection 一致 [V]
UCLASS(MinimalAPI) class UMoverDataCollectionLibrary : public UBlueprintFunctionLibrary {
    static void K2_AddDataToCollection(FMoverDataCollection& Collection, const int32& SourceAsRawBytes);
    static void K2_GetDataFromCollection(bool& DidSucceed, const FMoverDataCollection& Collection, int32& TargetAsRawBytes);
    static void ClearDataFromCollection(FMoverDataCollection& Collection);
};
```

`int32& TargetAsRawBytes` 上标了 `CustomThunk` + `CustomStructureParam`——蓝图层用的是引擎的
「万能结构体」技巧，运行时按调用点连接的具体结构体类型做内存重解释，这就是为什么 GASP 资产里
这个函数在不同调用点能接受不同的结构体类型（`S_MoverCustomInputs` 等）却仍是同一个蓝图节点。

### `IMoverInputProducerInterface` 精确签名 + 官方 canonical 用法

```cpp
// MoverSimulationTypes.h:508-525
UINTERFACE(MinimalAPI, BlueprintType) class UMoverInputProducerInterface : public UInterface {};
class IMoverInputProducerInterface : public IInterface {
    UFUNCTION(BlueprintNativeEvent)
    MOVER_API void ProduceInput(int32 SimTimeMs, FMoverInputCmdContext& InputCmdResult);
};
```

**官方范例的实现模式**（`MoverExamples/Private/MoverExamplesCharacter.cpp:138-232`，逐字节摘录）：

```cpp
void AMoverExamplesCharacter::ProduceInput_Implementation(int32 SimTimeMs, FMoverInputCmdContext& InputCmdResult)
{
    OnProduceInput((float)SimTimeMs, InputCmdResult);
}

void AMoverExamplesCharacter::OnProduceInput(float DeltaMs, FMoverInputCmdContext& OutInputCmd)
{
    FCharacterDefaultInputs& CharacterInputs =
        OutInputCmd.InputCollection.FindOrAddMutableDataByType<FCharacterDefaultInputs>();   // ★ 这就是 canonical 取法

    // ... 组装 CachedMoveInputIntent / CachedMoveInputVelocity ...
    const FVector FinalDirectionalIntent = CharacterInputs.ControlRotation.RotateVector(CachedMoveInputIntent);
    CharacterInputs.SetMoveInput(EMoveInputType::DirectionalIntent, FinalDirectionalIntent);
    // 或者：
    // CharacterInputs.SetMoveInput(EMoveInputType::Velocity, CachedMoveInputVelocity);

    CharacterInputs.OrientationIntent = FVector::ZeroVector;
    if (bHasAffirmativeMoveInput) {
        CharacterInputs.OrientationIntent = CharacterInputs.GetMoveInput().GetSafeNormal();
    }
}
```

**要点**：`FindOrAddMutableDataByType<T>()` 返回**引用**，直接改字段即可，不需要「构造后塞回集合」
这一步——集合本身就是原地存储。这与 GASP 蓝图侧 `K2_AddDataToCollection` 需要显式「写回」形成对照：
**C++ 路径拿引用直接改，蓝图路径必须显式调用 Add/Get 一对函数**，因为蓝图没有引用语义。

### `UMoverTrajectoryPredictor` —— Mover↔PoseSearch 的官方桥接（此前只是猜测，现已实锤）

```cpp
// MoverPoseSearchTrajectoryPredictor.h
UCLASS(MinimalAPI, BlueprintType, EditInlineNew)
class UMoverTrajectoryPredictor : public UObject, public IPoseSearchTrajectoryPredictorInterface {
    void Setup(UMoverComponent* InMoverComponent);
    virtual void Predict(FTransformTrajectory&, int32 NumPredictionSamples,
                          float SecondsPerPredictionSample, int32 NumHistorySamples) override;
    virtual void GetGravity(FVector& OutGravityAccel) override;
    virtual void GetCurrentState(FVector& OutPosition, FQuat& OutFacing, FVector& OutVelocity) override;
    virtual void GetVelocity(FVector& OutVelocity) override;
    virtual void GetAngularVelocity(FVector& OutAngularVelocityDegrees) override;

    bool bDisableGravity = false;
    FFrameRate MoverSamplingFrameRate = FFrameRate(60, 1);   // 查询 Mover 的采样率，可与轨迹输出采样率不同
};
```

> **这条直接证实了 `ue-gasp-motion-matching-data` / `ue-gasp-animgraph-warping` 里
> 「轨迹必须来自移动仿真」的论断不是一条需要项目自己搭桥的原则，而是引擎自带的现成类。**
> 项目不需要手写 Mover→PoseSearch 的轨迹转换代码，`Setup(MoverComponent)` 之后直接实现了
> `IPoseSearchTrajectoryPredictorInterface`。`MoverSamplingFrameRate`（默认 60fps）与
> PoseSearch 侧的 `SecondsPerPredictionSample` 解耦——可以用比输出轨迹更高的频率查询 Mover
> 再降采样，兼顾精度与轨迹平滑度。

### `CommonLegacyMovementSettings` 全字段（含单位，此前完全是 Runtime-open）

```cpp
// DefaultMovementSet/Settings/CommonLegacyMovementSettings.h
class UCommonLegacyMovementSettings : public UObject, public IMovementSettingsInterface {
    bool    bShouldRemainVertical = true;
    FName   GroundMovementModeName   = DefaultModeNames::Walking;
    FName   AirMovementModeName      = DefaultModeNames::Falling;
    FName   SwimmingMovementModeName = DefaultModeNames::Swimming;

    float MaxWalkSlopeCosine = 0.71f;             // cos(30°) ≈ 走 30° 以内的坡
    float FloorSweepDistance = 40.0f;              // cm
    bool  bUseFlatBaseForFloorChecks = true;       // 用平底而非圆底扫描，防止贴边缓慢下坠
    float PerchRadiusThreshold = 0.f;              // cm，越大越早触发「贴边下落」
    float MaxStepHeight = 40.0f;                    // cm，可上/越过的最大台阶高度

    float MaxSpeed = 800.f;                         // cm/s
    bool  bUseAccelerationForVelocityMove = true;
    float GroundFriction = 8.0f;
    bool  bUseSeparateBrakingFriction : 1;
    float BrakingFriction = 8.0f;
    float BrakingFrictionFactor = 2.0f;             // 默认 2 是历史遗留，1 才是真实拖曳方程
    float Deceleration = 4000.f;                    // cm/s²
    float Acceleration = 4000.f;                    // cm/s²
    float TurningRate = 500.f;                      // 度/秒；负数=瞬时转向（直接对齐目标朝向）
    float TurningBoost = 8.f;                       // 加速朝向变化以减少滑步的倍率
    bool  bIgnoreBaseRotation = false;

    float JumpUpwardsSpeed = 500.0f;                // cm/s
    float SwimmingStartImmersionDepth = 64.5f;      // cm
    float SwimmingIdealImmersionDepth = 51.66f;     // cm
    float SwimmingStopImmersionDepth  = 39.9f;      // cm
};
```

### `FFloorCheckResult` / `FFloorCheckSettings`（`MoveLibrary/FloorQueryUtils.h`）

```cpp
struct FFloorCheckSettings {
    float FloorSweepDistance = 40.0f;      // cm
    float MaxWalkSlopeCosine = 0.71f;
    bool  bUseFlatBaseForFloorChecks = true;
    float PerchRadiusThreshold = 0.f;      // cm
};
struct FFloorCheckResult {
    uint32 bBlockingHit : 1;
    uint32 bWalkableFloor : 1;
    uint32 bLineTrace : 1;      // 线迹命中而非胶囊扫掠命中（扫掠失败时的退化路径）
    float  LineDist;
    float  FloorDist;
    FHitResult HitResult;
    bool IsWalkableFloor() const;
};
```

### 两套并行的 Layered Move 系统（架构级事实，此前未区分）

Mover **同时**提供两套不共享基类的分层移动机制：

| | 旧式（`LayeredMove.h`） | 新式（`LayeredMoveBase.h`） |
|---|---|---|
| 基础类型 | `FLayeredMoveBase`（纯结构体） | `ULayeredMoveLogic`（`UCLASS`）+ `FLayeredMoveInstancedData`（结构体） |
| 蓝图可扩展 | 否（C++ only） | 是（`Blueprintable`） |
| 入队方式 | `QueueLayeredMove(TSharedPtr<FLayeredMoveBase>)` | `RegisterMove` 一次性注册类 + `QueueLayeredMoveActivation(Class)` 逐次触发 |
| 异步支持 | — | `SupportsAsync()` / `GenerateMove_Async` 等 `_Async` 变体 |
| 结束速度控制 | — | `FLayeredMoveFinishVelocitySettings`：`MaintainLastRootMotionVelocity` / `SetVelocity` / `ClampVelocity` |
| 优先级/混合 | `Priority` / `MixMode` 在结构体上 | 同名字段在 `ULayeredMoveLogic` 上 |

`AnimRootMotionLayeredMove.h` / `MultiJumpLayeredMove.h` / `LaunchMove.h` / `BasicLayeredMoves.h`
都挂在**旧式**目录下（`DefaultMovementSet/LayeredMoves/`），说明引擎内建的常见位移
（根运动、多段跳、发射）走的是旧式结构体系统，新式 `ULayeredMoveLogic` 更多是给项目自定义用的。

### 输入生产：组件级 vs 生产者组件级

```cpp
// MoverComponent.h:227-236
UPROPERTY(meta = (ObjectMustImplement = "/Script/Mover.MoverInputProducerInterface"))
bool bGatherInputFromAllInputProducerComponents;   // BeginPlay 时收集 owner 上所有实现该接口的组件
```

Owner Actor 上任意实现 `IMoverInputProducerInterface` 的组件都能贡献输入，不限于 Pawn 本体
——可以把玩家输入、AI 输入、调试注入拆成独立组件。

后端可换：`MoverStandaloneLiaison`（单机）vs `MoverNetworkPredictionLiaison`（联机），
且 5.8 的 Standalone 后端支持 **`bUseAsyncProduceInput`**——`ProduceInput` 可跑在 worker 线程，
此时其内部逻辑必须线程安全（GASP 若走 Chooser 求值那段要留意）。

### `UCharacterMoverComponent`

**路径**：`Source/Mover/Public/DefaultMovementSet/CharacterMoverComponent.h`

```cpp
#define UE_API MOVER_API
UCLASS(MinimalAPI, BlueprintType, Blueprintable, meta = (BlueprintSpawnableComponent))
class UCharacterMoverComponent : public UMoverComponent
```

> ⚠️ **`MinimalAPI` + 逐成员 `UE_API`，不是整类导出。** 搜 `class MOVER_API UCharacterMoverComponent`
> 会**零匹配**——本次实际踩到的坑。跨模块调用未标 `UE_API` 的成员，报的是**链接错误 LNK2019
> 而不是编译错误**。

```cpp
UCharacterMoverComponent();
virtual void BeginPlay() override;
bool GetHandleJump() const;          void SetHandleJump(bool);
bool GetHandleStanceChanges() const; void SetHandleStanceChanges(bool);
virtual bool IsCrouching() const;    // 与 GASP 资产提取的 CallFunc_IsCrouching_ReturnValue 一致 [V]
virtual bool IsFlying() const;
virtual bool IsFalling() const;      // 含跳跃引起的上升
virtual bool IsAirborne() const;     // Flying | Falling
virtual bool IsOnGround() const;
virtual bool IsSwimming() const;
```

内建蒙太奇复制（类注释：*"simple montage replication"*，来自 `MontageStateProvider.h`）与
`StanceModifier`（`EStanceMode`，GASP 的 `E_Stance` 对应此概念）。
`SetHandleStanceChanges(true)` 后组件自己处理蹲伏输入。

---

## Runtime-open —— 头文件确认不了，需要跑起来验

- `SuggestedMovementMode` 是否就是 GASP `MovementModeMap` 的实际写入点（见上方★标注）
- `bUseAsyncProduceInput` 开启后，GASP 那段 Chooser 求值（`CHT_RotationOffsetCurve`）是否线程安全
- `FLayeredMoveInstance` 与旧式 `FLayeredMoveBase` 混用时的优先级仲裁细节
- 各 `Modes/Async*Mode.h` 与非 Async 版本（如 `AsyncWalkingMode` vs `WalkingMode`）功能是否完全等价，
  还是 Async 版本阉割了部分特性
- `FMoverPredictTrajectoryParams` 与 `UMoverTrajectoryPredictor::Predict` 内部预测算法的精度/性能特征

---

## Sources

```
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MoverComponent.h:186,224-236,255-653
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MoverSimulationTypes.h:全文件（189-974 关键段）
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MoverDataModelTypes.h:全文件
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MoverTypes.h:全文件
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MovementMode.h:全文件
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MovementModeTransition.h:全文件
Engine/Plugins/Experimental/Mover/Source/Mover/Public/LayeredMove.h:1-70
Engine/Plugins/Experimental/Mover/Source/Mover/Public/LayeredMoveBase.h:全文件
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MoveLibrary/MovementUtilsTypes.h:全文件
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MoveLibrary/FloorQueryUtils.h:1-90
Engine/Plugins/Experimental/Mover/Source/Mover/Public/MoverPoseSearchTrajectoryPredictor.h:全文件
Engine/Plugins/Experimental/Mover/Source/Mover/Public/DefaultMovementSet/CharacterMoverComponent.h:全文件
Engine/Plugins/Experimental/Mover/Source/Mover/Public/DefaultMovementSet/Settings/CommonLegacyMovementSettings.h:全文件
Engine/Plugins/Experimental/MoverExamples/Source/MoverExamples/Private/MoverExamplesCharacter.cpp:138-232
```

`Source-confirmed against UE engine source, branch 5.8 @ 41cc5887dfbf (Build.version 5.8.1), on 2026-08-14`
