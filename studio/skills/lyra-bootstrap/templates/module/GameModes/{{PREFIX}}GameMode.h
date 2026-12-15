// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "ModularGameMode.h"
#include "UObject/PrimaryAssetId.h"

#include "{{PREFIX}}GameMode.generated.h"

class AController;
class APlayerController;
class U{{PREFIX}}ExperienceDefinition;
class U{{PREFIX}}PawnData;

/**
 * The one game mode. It does not define rules: it picks the experience (URL option → command
 * line → map world settings → project default), waits for it to load, and spawns players from
 * their PawnData. Rules live in GameState components the experience adds.
 */
UCLASS(Config = Game, Meta = (ShortTooltip = "The base game mode class used by this project."))
class {{MODULE_API}} A{{PREFIX}}GameMode : public AModularGameModeBase
{
	GENERATED_BODY()

public:
	A{{PREFIX}}GameMode(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	/** PawnData for InController: its player state's, else the experience default, else the asset manager default. */
	UFUNCTION(BlueprintCallable, Category = "{{PREFIX}}|Pawn")
	const U{{PREFIX}}PawnData* GetPawnDataForController(const AController* InController) const;

	/** Restarts Controller on the next frame (after a failed spawn, or a reset). */
	UFUNCTION(BlueprintCallable)
	void RequestPlayerRestartNextFrame(AController* Controller, bool bForceReset = false);

	//~ Begin AGameModeBase interface
	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
	virtual void InitGameState() override;
	virtual UClass* GetDefaultPawnClassForController_Implementation(AController* InController) override;
	virtual APawn* SpawnDefaultPawnAtTransform_Implementation(AController* NewPlayer, const FTransform& SpawnTransform) override;
	virtual void HandleStartingNewPlayer_Implementation(APlayerController* NewPlayer) override;
	virtual void FailedToRestartPlayer(AController* NewPlayer) override;
	//~ End AGameModeBase interface

protected:
	void OnExperienceLoaded(const U{{PREFIX}}ExperienceDefinition* CurrentExperience);
	bool IsExperienceLoaded() const;

	void HandleMatchAssignmentIfNotExpectingOne();
	void OnMatchAssignmentGiven(FPrimaryAssetId ExperienceId, const FString& ExperienceIdSource);
};
