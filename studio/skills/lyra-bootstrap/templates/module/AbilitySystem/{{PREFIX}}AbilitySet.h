// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "ActiveGameplayEffectHandle.h"
#include "Engine/DataAsset.h"
#include "GameplayAbilitySpecHandle.h"
#include "GameplayTagContainer.h"

#include "{{PREFIX}}AbilitySet.generated.h"

class UAttributeSet;
class UGameplayEffect;
class U{{PREFIX}}AbilitySystemComponent;
class U{{PREFIX}}GameplayAbility;

/** An ability to grant, with its level and the input tag that activates it. */
USTRUCT(BlueprintType)
struct F{{PREFIX}}AbilitySet_GameplayAbility
{
	GENERATED_BODY()

	UPROPERTY(EditDefaultsOnly, Category = Ability)
	TSubclassOf<U{{PREFIX}}GameplayAbility> Ability = nullptr;

	UPROPERTY(EditDefaultsOnly, Category = Ability)
	int32 AbilityLevel = 1;

	/** Routed from the input config to this ability (InputTag.*). */
	UPROPERTY(EditDefaultsOnly, Category = Ability, Meta = (Categories = "InputTag"))
	FGameplayTag InputTag;
};

/** A gameplay effect to apply while the set is granted. */
USTRUCT(BlueprintType)
struct F{{PREFIX}}AbilitySet_GameplayEffect
{
	GENERATED_BODY()

	UPROPERTY(EditDefaultsOnly, Category = GameplayEffect)
	TSubclassOf<UGameplayEffect> GameplayEffect = nullptr;

	UPROPERTY(EditDefaultsOnly, Category = GameplayEffect)
	float EffectLevel = 1.0f;
};

/** An attribute set to add while the set is granted. */
USTRUCT(BlueprintType)
struct F{{PREFIX}}AbilitySet_AttributeSet
{
	GENERATED_BODY()

	UPROPERTY(EditDefaultsOnly, Category = AttributeSet)
	TSubclassOf<UAttributeSet> AttributeSet;
};

/** Handles for everything one GiveToAbilitySystem call granted, so it can be taken back. */
USTRUCT(BlueprintType)
struct F{{PREFIX}}AbilitySet_GrantedHandles
{
	GENERATED_BODY()

	void AddAbilitySpecHandle(const FGameplayAbilitySpecHandle& Handle);
	void AddGameplayEffectHandle(const FActiveGameplayEffectHandle& Handle);
	void AddAttributeSet(UAttributeSet* Set);

	/** Removes everything granted. Authority only. */
	void TakeFromAbilitySystem(U{{PREFIX}}AbilitySystemComponent* ASC);

protected:
	UPROPERTY()
	TArray<FGameplayAbilitySpecHandle> AbilitySpecHandles;

	UPROPERTY()
	TArray<FActiveGameplayEffectHandle> GameplayEffectHandles;

	UPROPERTY()
	TArray<TObjectPtr<UAttributeSet>> GrantedAttributeSets;
};

/**
 * Abilities, effects and attribute sets granted together. PawnData and the AddAbilities
 * GameFeature action grant sets; never grant abilities one by one from gameplay code.
 */
UCLASS(BlueprintType, Const)
class {{MODULE_API}} U{{PREFIX}}AbilitySet : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
	/** Grants the set. Authority only. SourceObject is recorded on each spec. */
	void GiveToAbilitySystem(U{{PREFIX}}AbilitySystemComponent* ASC, F{{PREFIX}}AbilitySet_GrantedHandles* OutGrantedHandles, UObject* SourceObject = nullptr) const;

protected:
	UPROPERTY(EditDefaultsOnly, Category = "Gameplay Abilities", meta = (TitleProperty = Ability))
	TArray<F{{PREFIX}}AbilitySet_GameplayAbility> GrantedGameplayAbilities;

	UPROPERTY(EditDefaultsOnly, Category = "Gameplay Effects", meta = (TitleProperty = GameplayEffect))
	TArray<F{{PREFIX}}AbilitySet_GameplayEffect> GrantedGameplayEffects;

	UPROPERTY(EditDefaultsOnly, Category = "Attribute Sets", meta = (TitleProperty = AttributeSet))
	TArray<F{{PREFIX}}AbilitySet_AttributeSet> GrantedAttributes;
};
