// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Subsystems/WorldSubsystem.h"

#include "PocketLevelSystem.generated.h"

class ULocalPlayer;
class UPocketLevel;
class UPocketLevelInstance;

/** Creates and owns the pocket level instances of one world, one per (player, pocket level). */
UCLASS(MinimalAPI)
class UPocketLevelSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	/**
	 * Returns LocalPlayer's instance of PocketLevel, creating it at DesiredSpawnPoint (offset past
	 * existing instances so none overlap) if it does not exist yet. Null if the level cannot stream.
	 */
	POCKETWORLDS_API UPocketLevelInstance* GetOrCreatePocketLevelFor(ULocalPlayer* LocalPlayer, UPocketLevel* PocketLevel, FVector DesiredSpawnPoint);

private:
	UPROPERTY()
	TArray<TObjectPtr<UPocketLevelInstance>> PocketInstances;
};
