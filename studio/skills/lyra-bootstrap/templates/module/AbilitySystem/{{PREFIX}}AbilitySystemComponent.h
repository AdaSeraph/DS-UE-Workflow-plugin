// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "AbilitySystem/Abilities/{{PREFIX}}GameplayAbility.h"
#include "AbilitySystemComponent.h"

#include "{{PREFIX}}AbilitySystemComponent.generated.h"

class U{{PREFIX}}AbilityTagRelationshipMapping;

/**
 * The ability system component, the Lyra way: owned by the player state (so abilities survive
 * respawn), fed by input tags from the hero component, with activation groups and a tag
 * relationship mapping layered over the engine's block/cancel tags.
 */
UCLASS()
class {{MODULE_API}} U{{PREFIX}}AbilitySystemComponent : public UAbilitySystemComponent
{
	GENERATED_BODY()

public:
	U{{PREFIX}}AbilitySystemComponent(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin UAbilitySystemComponent interface
	virtual void InitAbilityActorInfo(AActor* InOwnerActor, AActor* InAvatarActor) override;
	//~ End UAbilitySystemComponent interface

	typedef TFunctionRef<bool(const U{{PREFIX}}GameplayAbility* Ability, FGameplayAbilitySpecHandle Handle)> TShouldCancelAbilityFunc;
	void CancelAbilitiesByFunc(TShouldCancelAbilityFunc ShouldCancelFunc, bool bReplicateCancelAbility);

	/** Cancels every running input-activated ability (e.g. when a menu opens). */
	void CancelInputActivatedAbilities(bool bReplicateCancelAbility);

	/** Input routed by tag from the hero component; consumed in ProcessAbilityInput. */
	void AbilityInputTagPressed(const FGameplayTag& InputTag);
	void AbilityInputTagReleased(const FGameplayTag& InputTag);

	/** Called once per frame by the player controller after input processing. */
	void ProcessAbilityInput(float DeltaTime, bool bGamePaused);
	void ClearAbilityInput();

	bool IsActivationGroupBlocked(E{{PREFIX}}AbilityActivationGroup Group) const;
	void AddAbilityToActivationGroup(E{{PREFIX}}AbilityActivationGroup Group, U{{PREFIX}}GameplayAbility* Ability);
	void RemoveAbilityFromActivationGroup(E{{PREFIX}}AbilityActivationGroup Group, U{{PREFIX}}GameplayAbility* Ability);
	void CancelActivationGroupAbilities(E{{PREFIX}}AbilityActivationGroup Group, U{{PREFIX}}GameplayAbility* IgnoreAbility, bool bReplicateCancelAbility);

	/** Sets the mapping that adds block/cancel/required tags per ability tag. */
	void SetTagRelationshipMapping(U{{PREFIX}}AbilityTagRelationshipMapping* NewMapping);

	/** The extra activation requirements the mapping adds for AbilityTags. */
	void GetAdditionalActivationTagRequirements(const FGameplayTagContainer& AbilityTags, FGameplayTagContainer& OutActivationRequired, FGameplayTagContainer& OutActivationBlocked) const;

protected:
	void TryActivateAbilitiesOnSpawn();

	//~ Begin UAbilitySystemComponent interface
	virtual void AbilitySpecInputPressed(FGameplayAbilitySpec& Spec) override;
	virtual void AbilitySpecInputReleased(FGameplayAbilitySpec& Spec) override;
	virtual void NotifyAbilityActivated(const FGameplayAbilitySpecHandle Handle, UGameplayAbility* Ability) override;
	virtual void NotifyAbilityEnded(FGameplayAbilitySpecHandle Handle, UGameplayAbility* Ability, bool bWasCancelled) override;
	virtual void ApplyAbilityBlockAndCancelTags(const FGameplayTagContainer& AbilityTags, UGameplayAbility* RequestingAbility, bool bEnableBlockTags, const FGameplayTagContainer& BlockTags, bool bExecuteCancelTags, const FGameplayTagContainer& CancelTags) override;
	//~ End UAbilitySystemComponent interface

	UPROPERTY()
	TObjectPtr<U{{PREFIX}}AbilityTagRelationshipMapping> TagRelationshipMapping;

	TArray<FGameplayAbilitySpecHandle> InputPressedSpecHandles;
	TArray<FGameplayAbilitySpecHandle> InputReleasedSpecHandles;
	TArray<FGameplayAbilitySpecHandle> InputHeldSpecHandles;

	int32 ActivationGroupCounts[(uint8)E{{PREFIX}}AbilityActivationGroup::MAX];
};
