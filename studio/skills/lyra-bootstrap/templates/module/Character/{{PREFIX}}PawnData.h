// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DataAsset.h"

#include "{{PREFIX}}PawnData.generated.h"

class APawn;
class U{{PREFIX}}AbilitySet;
class U{{PREFIX}}AbilityTagRelationshipMapping;
class U{{PREFIX}}InputConfig;

/**
 * Everything that defines a kind of pawn: its class, the ability sets it is granted, how its
 * abilities relate, and its input. Experiences name a default PawnData; the pawn class itself
 * stays a modular shell.
 */
UCLASS(BlueprintType, Const, Meta = (DisplayName = "{{PREFIX}} Pawn Data", ShortTooltip = "Data asset used to define a Pawn."))
class {{MODULE_API}} U{{PREFIX}}PawnData : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
	U{{PREFIX}}PawnData(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	/** The pawn class to spawn (usually a {{PREFIX}}Character Blueprint). */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Pawn")
	TSubclassOf<APawn> PawnClass;

	/** Ability sets granted to the pawn's ASC (on the player state). */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Abilities")
	TArray<TObjectPtr<U{{PREFIX}}AbilitySet>> AbilitySets;

	/** Block / cancel / required tag relationships between this pawn's abilities. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Abilities")
	TObjectPtr<U{{PREFIX}}AbilityTagRelationshipMapping> TagRelationshipMapping;

	/** Input actions and their tags for player-controlled pawns. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Input")
	TObjectPtr<U{{PREFIX}}InputConfig> InputConfig;
};
