# Lyra Game Phases (LyraGamePhaseSubsystem)

Location: `Source/LyraGame/AbilitySystem/Phases/`

Match flow (warmup → playing → post-game) modeled as **abilities on the GameState's ASC**, keyed by nested gameplay tags. 用嵌套 tag 表达阶段层级：父子共存，兄弟互斥。

## Semantics

- Each phase = a `ULyraGamePhaseAbility` subclass with a `GamePhaseTag` (e.g. `GamePhase.Playing.CaptureTheFlag`).
- Starting a phase cancels every active phase whose tag is **not an ancestor** of the new tag:
  - Start `GamePhase.Playing.PostGame` while `GamePhase.Playing.CaptureTheFlag` active → CTF ends, `GamePhase.Playing` (if separately active) survives.
  - Start `GamePhase.GameOver` → all `GamePhase.Playing*` end.
- Phases are ServerOnly abilities (`ReplicateNo`); phase state is server-side. Replicate outcomes via gameplay messages or replicated GameState fields.

## API

```cpp
ULyraGamePhaseSubsystem* Phases = World->GetSubsystem<ULyraGamePhaseSubsystem>();

// Start (server) — grants + activates on the GameState ASC
Phases->StartPhase(UMyPhase_Warmup::StaticClass(),
    FLyraGamePhaseDelegate::CreateUObject(this, &AMyGameState::OnWarmupEnded));

// Observe — fires immediately if already active
Phases->WhenPhaseStartsOrIsActive(FGameplayTag::RequestGameplayTag("GamePhase.Playing"),
    EPhaseTagMatchType::PartialMatch,   // parent tag observes all children
    FLyraGamePhaseTagDelegate::CreateUObject(this, &ThisClass::OnPlayingStarted));
Phases->WhenPhaseEnds(Tag, MatchType, Delegate);

// Query
bool bActive = Phases->IsPhaseActive(Tag); // MatchesTag (partial)
```

BP: the subsystem functions are BlueprintCallable; phase abilities themselves are usually BP subclasses of `ULyraGamePhaseAbility` (override K2 OnBeginPhase / drive timers, then `EndAbility` to advance).

## Typical pattern

```cpp
// In GameState/GameMode after experience load (server):
Phases->StartPhase(Phase_Warmup, OnWarmupEnd);
// Phase_Warmup BP: Wait 30s → StartPhase(Phase_Playing) — starting the sibling auto-ends warmup.
// Phase_Playing BP: listens for win condition message → StartPhase(Phase_PostGame).
```

## Gotchas

- The **GameState** must have a `ULyraAbilitySystemComponent` (Lyra's does, created in its constructor). Phases silently fail without it.
- `EPhaseTagMatchType::ExactMatch` vs `PartialMatch` matters for observers: partial on a parent tag fires for every child phase start.
- Phase ancestry is by tag hierarchy, not by ability class — design your tag tree first.
- Starting the same phase class twice runs two instances; guard with `IsPhaseActive` if needed.
