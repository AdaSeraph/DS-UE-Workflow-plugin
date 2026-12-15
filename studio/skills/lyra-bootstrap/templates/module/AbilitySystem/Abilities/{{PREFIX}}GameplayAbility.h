// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Abilities/GameplayAbility.h"

#include "{{PREFIX}}GameplayAbility.generated.h"

class AController;
class U{{PREFIX}}AbilitySystemComponent;

/** When an ability activates. */
UENUM(BlueprintType)
enum class E{{PREFIX}}AbilityActivationPolicy : uint8
{
	/** Once, when its input is pressed. */
	OnInputTriggered,

	/** Repeatedly while its input is held. */
	WhileInputActive,

	/** As soon as the avatar is set (passives). */
	OnSpawn
};

/** How an ability relates to other abilities that are running. */
UENUM(BlueprintType)
enum class E{{PREFIX}}AbilityActivationGroup : uint8
{
	/** Runs alongside anything. */
	Independent,

	/** Cancelled when another exclusive ability starts. */
	Exclusive_Replaceable,

	/** Blocks other exclusive abilities while it runs. */
	Exclusive_Blocking,

	MAX UMETA(Hidden)
};

/**
 * Base gameplay ability, the Lyra way: an activation policy (input / held / on spawn), an
 * activation group (exclusive or independent), and tag-relationship-aware requirements.
 * Instanced per actor so input events and prediction keys live on the instance.
 */
UCLASS(Abstract, HideCategories = Input, Meta = (ShortTooltip = "The base gameplay ability class used by this project."))
class {{MODULE_API}} U{{PREFIX}}GameplayAbility : public UGameplayAbility
{
	GENERATED_BODY()

	friend class U{{PREFIX}}AbilitySystemComponent;

public:
	U{{PREFIX}}GameplayAbility(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	UFUNCTION(BlueprintCallable, Category = "Ability")
	U{{PREFIX}}AbilitySystemComponent* Get{{PREFIX}}AbilitySystemComponentFromActorInfo() const;

	/** The controller of the avatar (or of the owner, for abilities on the player state). */
	UFUNCTION(BlueprintCallable, Category = "Ability")
	AController* GetControllerFromActorInfo() const;

	E{{PREFIX}}AbilityActivationPolicy GetActivationPolicy() const { return ActivationPolicy; }
	E{{PREFIX}}AbilityActivationGroup GetActivationGroup() const { return ActivationGroup; }

	/** Activates OnSpawn abilities once their avatar is set. */
	void TryActivateAbilityOnSpawn(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec) const;

	/** True if the ability may move to NewGroup now. */
	bool CanChangeActivationGroup(E{{PREFIX}}AbilityActivationGroup NewGroup) const;

	/** Moves a running ability to NewGroup. */
	bool ChangeActivationGroup(E{{PREFIX}}AbilityActivationGroup NewGroup);

protected:
	UFUNCTION(BlueprintCallable, BlueprintPure = false, Category = "Ability", Meta = (ExpandBoolAsExecs = "ReturnValue", DisplayName = "CanChangeActivationGroup"))
	bool K2_CanChangeActivationGroup(E{{PREFIX}}AbilityActivationGroup NewGroup) const;

	UFUNCTION(BlueprintCallable, BlueprintPure = false, Category = "Ability", Meta = (ExpandBoolAsExecs = "ReturnValue", DisplayName = "ChangeActivationGroup"))
	bool K2_ChangeActivationGroup(E{{PREFIX}}AbilityActivationGroup NewGroup);

	//~ Begin UGameplayAbility interface
	virtual bool CanActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo, const FGameplayTagContainer* SourceTags, const FGameplayTagContainer* TargetTags, FGameplayTagContainer* OptionalRelevantTags) const override;
	virtual void SetCanBeCanceled(bool bCanBeCanceled) override;
	virtual void OnGiveAbility(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec) override;
	virtual bool DoesAbilitySatisfyTagRequirements(const UAbilitySystemComponent& AbilitySystemComponent, const FGameplayTagContainer* SourceTags, const FGameplayTagContainer* TargetTags, FGameplayTagContainer* OptionalRelevantTags) const override;
	//~ End UGameplayAbility interface

	/** Called when the pawn avatar is set; Blueprint hook below. */
	virtual void OnPawnAvatarSet();

	UFUNCTION(BlueprintImplementableEvent, Category = Ability, DisplayName = "OnPawnAvatarSet")
	void K2_OnPawnAvatarSet();

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Ability Activation")
	E{{PREFIX}}AbilityActivationPolicy ActivationPolicy;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Ability Activation")
	E{{PREFIX}}AbilityActivationGroup ActivationGroup;
};
