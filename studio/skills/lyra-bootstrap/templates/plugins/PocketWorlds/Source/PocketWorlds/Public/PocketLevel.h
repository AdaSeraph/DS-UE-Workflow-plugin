// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DataAsset.h"

#include "PocketLevel.generated.h"

class UWorld;

/** A small level streamed in per local player (character previews, inspect screens). */
UCLASS(MinimalAPI, BlueprintType)
class UPocketLevel : public UDataAsset
{
	GENERATED_BODY()

public:
	/** The level to stream in. Keep it small: it is instanced once per local player. */
	UPROPERTY(EditAnywhere, Category = "Streaming")
	TSoftObjectPtr<UWorld> Level;

	/** Extent of the level; instances for different players are spaced by this so they never overlap. */
	UPROPERTY(EditAnywhere, Category = "Streaming")
	FVector Bounds = FVector(2000.0, 2000.0, 2000.0);
};
