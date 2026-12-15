// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "AbilitySystem/{{PREFIX}}AbilitySet.h"
#include "GameFeatures/GameFeatureAction_WorldActionBase.h"

#include "GameFeatureAction_AddAbilities.generated.h"

class AActor;
class UAttributeSet;
class UGameplayAbility;
struct FComponentRequestHandle;

USTRUCT(BlueprintType)
struct F{{PREFIX}}AbilityGrant
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = Abilities, meta = (AssetBundles = "Client,Server"))
	TSoftClassPtr<UGameplayAbility> AbilityType;
};

USTRUCT(BlueprintType)
struct F{{PREFIX}}AttributeSetGrant
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = Attributes, meta = (AssetBundles = "Client,Server"))
	TSoftClassPtr<UAttributeSet> AttributeSetType;
};

/** What to grant to actors of one class. */
USTRUCT()
struct F{{PREFIX}}GameFeatureAbilitiesEntry
{
	GENERATED_BODY()

	/** Usually the player state class (where the ASC lives). */
	UPROPERTY(EditAnywhere, Category = "Abilities")
	TSoftClassPtr<AActor> ActorClass;

	UPROPERTY(EditAnywhere, Category = "Abilities")
	TArray<F{{PREFIX}}AbilityGrant> GrantedAbilities;

	UPROPERTY(EditAnywhere, Category = "Attributes")
	TArray<F{{PREFIX}}AttributeSetGrant> GrantedAttributes;

	UPROPERTY(EditAnywhere, Category = "Attributes", meta = (AssetBundles = "Client,Server"))
	TArray<TSoftObjectPtr<const U{{PREFIX}}AbilitySet>> GrantedAbilitySets;
};

/**
 * GameFeature action: grants abilities, attribute sets and ability sets to actors of the listed
 * classes while active (authority only). Fires when the actor registers or when its player
 * state reports its PawnData abilities are ready.
 */
UCLASS(MinimalAPI, meta = (DisplayName = "Add Abilities"))
class UGameFeatureAction_AddAbilities final : public UGameFeatureAction_WorldActionBase
{
	GENERATED_BODY()

public:
	//~ Begin UGameFeatureAction interface
	virtual void OnGameFeatureDeactivating(FGameFeatureDeactivatingContext& Context) override;
	//~ End UGameFeatureAction interface

	UPROPERTY(EditAnywhere, Category = "Abilities", meta = (TitleProperty = "ActorClass", ShowOnlyInnerProperties))
	TArray<F{{PREFIX}}GameFeatureAbilitiesEntry> AbilitiesList;

private:
	struct FActorExtensions
	{
		TArray<FGameplayAbilitySpecHandle> Abilities;
		TArray<TWeakObjectPtr<UAttributeSet>> Attributes;
		TArray<F{{PREFIX}}AbilitySet_GrantedHandles> AbilitySetHandles;
	};

	struct FPerContextData
	{
		TMap<TWeakObjectPtr<AActor>, FActorExtensions> ActiveExtensions;
		TArray<TSharedPtr<FComponentRequestHandle>> ComponentRequests;
	};

	TMap<FGameFeatureStateChangeContext, FPerContextData> ContextData;

	//~ Begin UGameFeatureAction_WorldActionBase interface
	virtual void AddToWorld(const FWorldContext& WorldContext, const FGameFeatureStateChangeContext& ChangeContext) override;
	//~ End UGameFeatureAction_WorldActionBase interface

	void Reset(FPerContextData& ActiveData);
	void HandleActorExtension(AActor* Actor, FName EventName, int32 EntryIndex, FGameFeatureStateChangeContext ChangeContext);
	void AddActorAbilities(AActor* Actor, const F{{PREFIX}}GameFeatureAbilitiesEntry& AbilitiesEntry, FPerContextData& ActiveData);
	void RemoveActorAbilities(AActor* Actor, FPerContextData& ActiveData);
};
