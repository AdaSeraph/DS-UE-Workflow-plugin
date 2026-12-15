---
name: ue-ai-combat-behavior
description: Enemy combat AI wiring Behavior Trees to an ability/action system. Triggers on enemy AI, minion, bot, BTTask/BTService/BTDecorator, EnvQueryContext, AIController perception, chase/attack/flee, MonsterData. 中文触发：敌人 AI/怪物行为/行为树攻击/低血逃跑。Fundamentals → ue-ai-navigation.
user-invocable: true
metadata:
  version: 1.0.0
  source: ActionRoguelike (UE 5.6) / AI
  argument-hint: '[enemy AI question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-ai-combat-behavior/SKILL.md
---

> **DSH invocation:** `/ue-ai-combat-behavior [enemy AI question]`

# UE AI Combat Behavior

You are an expert at building enemy combat AI in Unreal Engine C++ where the Behavior
Tree drives a **gameplay ability/action system** rather than hard-coding attacks in BT
nodes. This is the ActionRoguelike minion pattern: the BT decides *when* to attack; the
Action System decides *how*. This separation keeps abilities reusable between players
and AI, and keeps BT nodes thin.

This skill covers the combat-specific glue. For NavMesh, perception config, EQS
mechanics, Blackboard basics, and State Trees, use `ue-ai-navigation`.

## Activation / 何时用

- Trigger —— 让 AI 使用能力/技能（而不只是移动和播动画）
- Trigger —— 编写自定义 BT Task / Service / Decorator 或 EnvQueryContext
- Trigger —— AI 的「巡逻 → 发现 → 追击 → 攻击 → 逃跑/治疗」状态流

**不适用**：NavMesh 生成、感知配置、EQS 本身的写法 → `ue-ai-navigation`；能力内部实现 → `ue-gameplay-abilities`。本 skill 只管**行为树与能力系统的接缝**。


## The pattern

```
ARogueAIController (server-only)
  ├── UBehaviorTreeComponent  → runs the combat BT
  ├── UBlackboard             → TargetActor, LastKnownLocation, AttackRange, ...
  └── UAIPerceptionComponent  → sight/hearing → writes TargetActor

ARogueAICharacter (the minion pawn)
  ├── URogueActionComponent   → holds attack actions + attributes (shared with players!)
  ├── implements IGenericTeamAgentInterface   → friend/foe for perception
  ├── implements IRogueSignificanceInterface  → LOD its ticking (see ue-performance-optimization)
  └── MonsterData (UDataAsset) → which abilities/attributes/mesh to grant

Behavior Tree
  ├── Service  CheckAttackRange   → sets bWithinAttackRange on Blackboard
  ├── Decorator CheckHealth       → "am I below X% HP?" gates the flee/heal branch
  └── Task     StartAction        → activates an ability by GameplayTag
```

The key idea: BT nodes talk to the AI in the same vocabulary players use — GameplayTags
and the ActionComponent — so a "MinionRangedAttack" action works whether triggered by AI
or a player.

## Custom BT Task: activate an ability by tag

The most reused node. It's tiny because all the attack logic lives in the Action:

```cpp
UCLASS()
class URogueBTTask_StartAction : public UBTTaskNode
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, Category="Action")
    FGameplayTag ActionName;                 // e.g. Action.RangedAttack
    virtual EBTNodeResult::Type ExecuteTask(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory) override;
};

EBTNodeResult::Type URogueBTTask_StartAction::ExecuteTask(UBehaviorTreeComponent& OwnerComp, uint8*)
{
    APawn* Pawn = OwnerComp.GetAIOwner()->GetPawn();
    URogueActionComponent* AC = URogueActionComponent::GetActionComponent(Pawn);
    if (!AC) return EBTNodeResult::Failed;
    // Instigator = the AI itself. The action handles montage, cooldown, projectile spawn.
    const bool bSuccess = AC->StartActionByName(Pawn, ActionName);
    return bSuccess ? EBTNodeResult::Succeeded : EBTNodeResult::Failed;
}
```

For an attack that must *finish* (play a montage, then fire) before the BT continues,
either make the node latent (return `InProgress`, call `FinishLatentTask` on the action's
completion delegate) or gate the follow-up with a `Wait`. Keep the projectile/melee trace
inside the Action (or an `AnimNotify` — see `ue-animation-system`), not in the BT.

## Custom BT Service: keep the Blackboard in sync

Services run on an interval while their subtree is active — ideal for the cheap,
periodic knowledge updates the tree branches on. Example: is the target in attack range?

```cpp
URogueBTService_CheckAttackRange::URogueBTService_CheckAttackRange() { Interval = 0.5f; }

void URogueBTService_CheckAttackRange::TickNode(UBehaviorTreeComponent& OwnerComp, uint8*, float)
{
    UBlackboardComponent* BB = OwnerComp.GetBlackboardComponent();
    AActor* Target = Cast<AActor>(BB->GetValueAsObject(TargetActorKey.SelectedKeyName));
    AAIController* AI = OwnerComp.GetAIOwner();
    if (Target && AI && AI->GetPawn())
    {
        float Dist = FVector::Distance(Target->GetActorLocation(), AI->GetPawn()->GetActorLocation());
        bool bLineOfSight = AI->LineOfSightTo(Target);
        BB->SetValueAsBool(AttackRangeKey.SelectedKeyName, Dist <= MaxAttackRange && bLineOfSight);
    }
    else
    {
        BB->SetValueAsBool(AttackRangeKey.SelectedKeyName, false);
    }
}
```

Use `FBlackboardKeySelector` for keys so designers rewire them without code. Include line
of sight, not just distance, or ranged minions fire through walls. Keep `Interval` around
0.3–0.5s; per-frame range checks are wasted work.

## Custom BT Decorator: gate a branch on an attribute

Decorators are conditions. A low-health decorator gates the "flee & heal" branch. Because
health changes via a delegate, register in `OnBecomeRelevant` and request re-evaluation
when it changes instead of polling:

```cpp
bool URogueBTDecorator_CheckHealth::CalculateRawConditionValue(UBehaviorTreeComponent& OwnerComp, uint8*) const
{
    APawn* Pawn = OwnerComp.GetAIOwner()->GetPawn();
    URogueActionComponent* AC = URogueActionComponent::GetActionComponent(Pawn);
    float Health    = AC->GetAttributeValue(SharedGameplayTags::Attribute_Health);
    float HealthMax = AC->GetAttributeValue(SharedGameplayTags::Attribute_HealthMax);
    return (Health / HealthMax) <= LowHealthFraction;   // e.g. 0.3 == below 30%
}
```

Set `FlowAbortMode = EBTFlowAbortMode::Both` so dropping below the threshold *interrupts*
the current attack and jumps to fleeing. Bind to the attribute-changed delegate in
`OnBecomeRelevant` (and unbind in `OnCeaseRelevant`) so the abort is event-driven.

## EnvQueryContext: resolve the Blackboard target for EQS

EQS tests are written relative to a *context* (e.g. "distance to the enemy"). A custom
context resolves the AI's current `TargetActor` from its Blackboard so cover/attack
queries can reason about it:

```cpp
void URogueQueryContext_TargetActor::ProvideContext(FEnvQueryInstance& QI, FEnvQueryContextData& CD) const
{
    APawn* QuerierPawn = Cast<APawn>(QI.Owner.Get());
    AAIController* Controller = Cast<AAIController>(QuerierPawn->GetController());
    AActor* Target = Cast<AActor>(Controller->GetBlackboardComponent()->GetValueAsObject(TargetActorName));
    UEnvQueryItemType_Actor::SetContextHelper(CD, Target);
}
```

A sibling `QueryContext_AlivePlayers` returns all living players as contexts — useful for
"spawn away from players" gamemode queries too (see `ue-spawning-gamemode`). Use
`UEnvQueryItemType_Actor::SetContextHelper` for a single actor, and the `TArray` overload
for multiple.

## AIController: track targets via perception

The controller is server-only. Configure perception in the constructor, and on a
successful sight stimulus write the actor into the Blackboard `TargetActor` key — that
one key is what the whole tree pivots on:

```cpp
void ARogueAIController::OnPerceptionUpdated(AActor* Actor, FAIStimulus Stimulus)
{
    if (Stimulus.WasSuccessfullySensed())
        GetBlackboardComponent()->SetValueAsObject("TargetActor", Actor);
}
```

You can register a Blackboard observer (`RegisterObserver` on the TargetActor key) to
react the instant the target changes — e.g. set focus. Run the BT in `BeginPlay`/
`OnPossess` via `RunBehaviorTree(BehaviorTree)`.

## The AI character: shared ability system + interfaces

The minion pawn owns a `URogueActionComponent` — **the same component players use** — so
attacks, damage, and attributes go through one system. It implements a few interfaces:

- `IGenericTeamAgentInterface` (`GetGenericTeamId`) so perception knows friend from foe.
- `IRogueActionSystemInterface` (`GetActionComponent`) so generic code (damage, BT nodes)
  can fetch the component off any actor without casting to a concrete class.
- `IRogueSignificanceInterface` so distant minions tick less (see
  `ue-performance-optimization`).

On spawn, drive configuration from a `UMonsterData` DataAsset (mesh, attribute set class,
default actions, reward) rather than hard-coding per enemy — the gamemode async-loads it
and grants the actions (see `ue-spawning-gamemode`). Bind `OnHealthAttributeChanged` to
flash the mesh on hit and to trigger death, and use a `NetMulticast, Unreliable` RPC
(`MulticastPlayAttackFX`) for attack cosmetics so every client sees the swing.

## Behavior tree shape (roam → see → chase → attack → flee/heal)

```
Selector
├─ [Decorator: CheckHealth < 30%, AbortMode=Both]  Flee & Heal
│    Sequence: MoveTo(cover via EQS) → StartAction(Heal) → Wait
├─ [Decorator: Blackboard TargetActor IsSet]        Engage
│    Selector
│    ├─ [Decorator: bWithinAttackRange]  StartAction(Attack)   (Service: CheckAttackRange)
│    └─ MoveTo(TargetActor)                                    // chase
└─ Roam: EQS/GetRandomReachablePoint → MoveTo → Wait
```

Order matters: fleeing outranks engaging, engaging outranks roaming. Put
`CheckAttackRange` as a service on the Engage branch so it only runs when there's a
target.

## Common mistakes

- **Putting attack logic in the BT task.** The task should just `StartActionByName`; the
  Action owns the montage, cooldown, and damage. Otherwise players and AI diverge.
- **Polling health/range every frame.** Services on a 0.3–0.5s interval and event-driven
  decorators are enough and far cheaper.
- **Range check without line of sight.** Ranged AI shoots through walls. Combine distance
  with `LineOfSightTo`.
- **AI logic on clients.** `AAIController` and the BT exist only on the server. Replicate
  results through the pawn's replicated state / multicast FX, never assume the BT ran on
  a client.
- **Hard-coding enemy stats.** Drive from a DataAsset so designers add enemies without
  C++.
- **Decorator without an abort mode.** A minion keeps attacking while dying because the
  low-health branch never interrupts. Set `FlowAbortMode`.

## Verification Checklist

- [ ] BT Task 只负责请求激活（`StartActionByName` / 按 tag 激活），攻击逻辑在 ability 里
- [ ] 血量、距离等状态用 Service（0.3–0.5s 间隔）或事件驱动 —— **没有每帧轮询**
- [ ] 距离判定配合了视线检测 —— 否则远程 AI 隔墙开火
- [ ] AI 逻辑只在服务端跑（`AAIController` / BT 客户端不存在）；结果经复制状态或 multicast 下发，**没有任何地方假设客户端跑过 BT**
- [ ] 敌人数值来自 DataAsset，没有硬编码在 Task/Service 里
- [ ] 需要打断的分支（低血切逃跑）其 Decorator 设了 `FlowAbortMode` —— 漏设会导致小兵边死边打
- [ ] 需要「播完montage 再继续」的攻击用 latent task，不是发完就返回 Succeeded


## Related skills

- `ue-ai-navigation` — NavMesh, perception config, EQS generators/tests, Blackboard, BT
  fundamentals, State Trees
- `ue-action-system` — the abilities/attributes the BT drives
- `ue-spawning-gamemode` — spawning minions from DataTables + async-loaded MonsterData
- `ue-performance-optimization` — significance-based tick LOD for large minion counts
- `ue-animation-system` — attack montages and melee AnimNotify hit windows
