# Lyra Teams System

Location: `Source/LyraGame/Teams/`

## Architecture

- `ULyraTeamSubsystem` (UWorldSubsystem) is the query hub: `FindTeamFromActor`, `CompareTeams` → `ELyraTeamComparison{OnSameTeam, DifferentTeams, InvalidArgument}`, `CanCauseDamage` (friendly-fire policy — consumed by `ULyraDamageExecution`), and per-team gameplay tag stacks (`AddTeamTagStack/RemoveTeamTagStack/GetTeamTagStackCount`).
- Team state lives in replicated info actors: `ALyraTeamPublicInfo` / `ALyraTeamPrivateInfo` (base `ALyraTeamInfoBase`), registered with the subsystem via `RegisterTeamInfo`. Public info carries the `ULyraTeamDisplayAsset` (colors, textures, names — applied to meshes/UI).
- `ILyraTeamAgentInterface` (extends `IGenericTeamAgentInterface`) marks actors that belong to a team (PlayerState, controllers, buildings). Implementers must expose `GetOnTeamIndexChangedDelegate()` and call `ConditionalBroadcastTeamChanged` on change. 队伍归属通过接口而不是基类，任何 Actor 都能加入队伍。
- `ULyraTeamCreationComponent` — a GameState component added by an experience (via GameFeatureAction_AddComponents). On **HighPriority** experience-loaded it runs `ServerCreateTeams` + `ServerAssignPlayersToTeams` (server only), so teams exist before players spawn.

## Recipes

**Make an actor team-aware**: implement `ILyraTeamAgentInterface`, back it with a replicated `FGenericTeamId`, broadcast changes:
```cpp
void AMyActor::SetGenericTeamId(const FGenericTeamId& NewId) override
{
    if (HasAuthority()) { const FGenericTeamId Old = MyTeamID; MyTeamID = NewId;
        ConditionalBroadcastTeamChanged(this, Old, NewId); }
}
FOnLyraTeamIndexChangedDelegate* GetOnTeamIndexChangedDelegate() override { return &OnTeamChangedDelegate; }
```

**Query team relationship**: `TeamSubsystem->CompareTeams(A, B)` or `CanCauseDamage(Instigator, Target)` (also allows self-damage per its rules).

**Observe team changes / colors in BP**: `UAsyncAction_ObserveTeam` (fires on team index change) and `UAsyncAction_ObserveTeamColors` (also fires when display asset changes). C++: bind `GetTeamDisplayAssetChangedDelegate(TeamId)`.

**Change team counts / assignment policy**: subclass or edit `ULyraTeamCreationComponent` (TeamsToCreate map: TeamId → DisplayAsset; override `GetLeastPopulatedTeamID` logic for assignment).

## Gotchas

- Team assignment happens on HighPriority experience-load; anything reading teams in normal-priority callbacks is safe, but code running before experience load sees no teams.
- `FindTeamFromActor` walks: team agent interface → instigator → PlayerState fallback. Pawns typically delegate to their PlayerState (which implements the interface).
- Display assets are looked up through public team info; on clients they may arrive after the team index — use the observe-colors async node rather than reading once.
