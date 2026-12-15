// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DataAsset.h"
#include "GameplayTagContainer.h"

#include "{{PREFIX}}AbilityTagRelationshipMapping.generated.h"

/** What an ability carrying AbilityTag blocks, cancels and needs. */
USTRUCT()
struct F{{PREFIX}}AbilityTagRelationship
{
	GENERATED_BODY()

	/** The ability tag this row applies to. */
	UPROPERTY(EditAnywhere, Category = Ability, meta = (Categories = "Gameplay.Action"))
	FGameplayTag AbilityTag;

	/** Abilities with these tags cannot start while this one runs. */
	UPROPERTY(EditAnywhere, Category = Ability)
	FGameplayTagContainer AbilityTagsToBlock;

	/** Abilities with these tags are cancelled when this one starts. */
	UPROPERTY(EditAnywhere, Category = Ability)
	FGameplayTagContainer AbilityTagsToCancel;

	/** The owner must have these tags for this ability to start. */
	UPROPERTY(EditAnywhere, Category = Ability)
	FGameplayTagContainer ActivationRequiredTags;

	/** The owner must not have these tags for this ability to start. */
	UPROPERTY(EditAnywhere, Category = Ability)
	FGameplayTagContainer ActivationBlockedTags;
};

/** One table of ability-to-ability relationships, set on the ASC through PawnData. */
UCLASS()
class {{MODULE_API}} U{{PREFIX}}AbilityTagRelationshipMapping : public UDataAsset
{
	GENERATED_BODY()

public:
	/** Adds the block and cancel tags for every row matching AbilityTags. */
	void GetAbilityTagsToBlockAndCancel(const FGameplayTagContainer& AbilityTags, FGameplayTagContainer* OutTagsToBlock, FGameplayTagContainer* OutTagsToCancel) const;

	/** Adds the required and blocked activation tags for every row matching AbilityTags. */
	void GetRequiredAndBlockedActivationTags(const FGameplayTagContainer& AbilityTags, FGameplayTagContainer* OutActivationRequired, FGameplayTagContainer* OutActivationBlocked) const;

	/** True if an ability with ActionTags is cancelled by one with AbilityTag. */
	bool IsAbilityCancelledByTag(const FGameplayTagContainer& AbilityTags, const FGameplayTag& ActionTag) const;

private:
	UPROPERTY(EditAnywhere, Category = Ability, meta = (TitleProperty = "AbilityTag"))
	TArray<F{{PREFIX}}AbilityTagRelationship> AbilityTagRelationships;
};
