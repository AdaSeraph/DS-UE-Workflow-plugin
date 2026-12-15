// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"

#include "AbilitySystem/{{PREFIX}}AbilityTagRelationshipMapping.h"
#include "GameFramework/Pawn.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}AbilitySystemComponent)

U{{PREFIX}}AbilitySystemComponent::U{{PREFIX}}AbilitySystemComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	FMemory::Memzero(ActivationGroupCounts, sizeof(ActivationGroupCounts));
}

void U{{PREFIX}}AbilitySystemComponent::InitAbilityActorInfo(AActor* InOwnerActor, AActor* InAvatarActor)
{
	FGameplayAbilityActorInfo* ActorInfo = AbilityActorInfo.Get();
	const bool bHasNewPawnAvatar = Cast<APawn>(InAvatarActor) && ActorInfo && InAvatarActor != ActorInfo->AvatarActor;

	Super::InitAbilityActorInfo(InOwnerActor, InAvatarActor);

	if (bHasNewPawnAvatar)
	{
		// Tell every ability instance its pawn changed (respawn), then start passives.
		for (const FGameplayAbilitySpec& Spec : ActivatableAbilities.Items)
		{
			for (UGameplayAbility* Instance : Spec.GetAbilityInstances())
			{
				if (U{{PREFIX}}GameplayAbility* AbilityInstance = Cast<U{{PREFIX}}GameplayAbility>(Instance))
				{
					AbilityInstance->OnPawnAvatarSet();
				}
			}
		}
		TryActivateAbilitiesOnSpawn();
	}
}

void U{{PREFIX}}AbilitySystemComponent::TryActivateAbilitiesOnSpawn()
{
	ABILITYLIST_SCOPE_LOCK();
	for (const FGameplayAbilitySpec& Spec : ActivatableAbilities.Items)
	{
		if (const U{{PREFIX}}GameplayAbility* AbilityCDO = Cast<U{{PREFIX}}GameplayAbility>(Spec.Ability))
		{
			AbilityCDO->TryActivateAbilityOnSpawn(AbilityActorInfo.Get(), Spec);
		}
	}
}

void U{{PREFIX}}AbilitySystemComponent::CancelAbilitiesByFunc(TShouldCancelAbilityFunc ShouldCancelFunc, bool bReplicateCancelAbility)
{
	ABILITYLIST_SCOPE_LOCK();
	for (const FGameplayAbilitySpec& Spec : ActivatableAbilities.Items)
	{
		if (!Spec.IsActive())
		{
			continue;
		}

		for (UGameplayAbility* Instance : Spec.GetAbilityInstances())
		{
			U{{PREFIX}}GameplayAbility* AbilityInstance = Cast<U{{PREFIX}}GameplayAbility>(Instance);
			if (AbilityInstance && ShouldCancelFunc(AbilityInstance, Spec.Handle))
			{
				if (AbilityInstance->CanBeCanceled())
				{
					AbilityInstance->CancelAbility(Spec.Handle, AbilityActorInfo.Get(), AbilityInstance->GetCurrentActivationInfo(), bReplicateCancelAbility);
				}
				else
				{
					UE_LOG(Log{{PREFIX}}AbilitySystem, Error, TEXT("CancelAbilitiesByFunc: cannot cancel %s, it is not cancellable."), *AbilityInstance->GetName());
				}
			}
		}
	}
}

void U{{PREFIX}}AbilitySystemComponent::CancelInputActivatedAbilities(bool bReplicateCancelAbility)
{
	CancelAbilitiesByFunc([](const U{{PREFIX}}GameplayAbility* Ability, FGameplayAbilitySpecHandle)
	{
		const E{{PREFIX}}AbilityActivationPolicy Policy = Ability->GetActivationPolicy();
		return Policy == E{{PREFIX}}AbilityActivationPolicy::OnInputTriggered || Policy == E{{PREFIX}}AbilityActivationPolicy::WhileInputActive;
	}, bReplicateCancelAbility);
}

void U{{PREFIX}}AbilitySystemComponent::AbilitySpecInputPressed(FGameplayAbilitySpec& Spec)
{
	Super::AbilitySpecInputPressed(Spec);

	// Abilities listen for input through replicated events (WaitInputPress), not bReplicateInputDirectly.
	if (Spec.IsActive())
	{
		const UGameplayAbility* Instance = Spec.GetPrimaryInstance();
		const FPredictionKey PredictionKey = Instance ? Instance->GetCurrentActivationInfo().GetActivationPredictionKey() : FPredictionKey();
		InvokeReplicatedEvent(EAbilityGenericReplicatedEvent::InputPressed, Spec.Handle, PredictionKey);
	}
}

void U{{PREFIX}}AbilitySystemComponent::AbilitySpecInputReleased(FGameplayAbilitySpec& Spec)
{
	Super::AbilitySpecInputReleased(Spec);

	if (Spec.IsActive())
	{
		const UGameplayAbility* Instance = Spec.GetPrimaryInstance();
		const FPredictionKey PredictionKey = Instance ? Instance->GetCurrentActivationInfo().GetActivationPredictionKey() : FPredictionKey();
		InvokeReplicatedEvent(EAbilityGenericReplicatedEvent::InputReleased, Spec.Handle, PredictionKey);
	}
}

void U{{PREFIX}}AbilitySystemComponent::AbilityInputTagPressed(const FGameplayTag& InputTag)
{
	if (!InputTag.IsValid())
	{
		return;
	}

	for (const FGameplayAbilitySpec& Spec : ActivatableAbilities.Items)
	{
		if (Spec.Ability && Spec.GetDynamicSpecSourceTags().HasTagExact(InputTag))
		{
			InputPressedSpecHandles.AddUnique(Spec.Handle);
			InputHeldSpecHandles.AddUnique(Spec.Handle);
		}
	}
}

void U{{PREFIX}}AbilitySystemComponent::AbilityInputTagReleased(const FGameplayTag& InputTag)
{
	if (!InputTag.IsValid())
	{
		return;
	}

	for (const FGameplayAbilitySpec& Spec : ActivatableAbilities.Items)
	{
		if (Spec.Ability && Spec.GetDynamicSpecSourceTags().HasTagExact(InputTag))
		{
			InputReleasedSpecHandles.AddUnique(Spec.Handle);
			InputHeldSpecHandles.Remove(Spec.Handle);
		}
	}
}

void U{{PREFIX}}AbilitySystemComponent::ProcessAbilityInput(float DeltaTime, bool bGamePaused)
{
	TArray<FGameplayAbilitySpecHandle, TInlineAllocator<8>> AbilitiesToActivate;

	// Held input keeps WhileInputActive abilities running.
	for (const FGameplayAbilitySpecHandle& Handle : InputHeldSpecHandles)
	{
		if (const FGameplayAbilitySpec* Spec = FindAbilitySpecFromHandle(Handle))
		{
			const U{{PREFIX}}GameplayAbility* AbilityCDO = Cast<U{{PREFIX}}GameplayAbility>(Spec->Ability);
			if (AbilityCDO && !Spec->IsActive() && AbilityCDO->GetActivationPolicy() == E{{PREFIX}}AbilityActivationPolicy::WhileInputActive)
			{
				AbilitiesToActivate.AddUnique(Spec->Handle);
			}
		}
	}

	// Presses either feed a running ability or start an OnInputTriggered one.
	for (const FGameplayAbilitySpecHandle& Handle : InputPressedSpecHandles)
	{
		if (FGameplayAbilitySpec* Spec = FindAbilitySpecFromHandle(Handle))
		{
			Spec->InputPressed = true;
			if (Spec->IsActive())
			{
				AbilitySpecInputPressed(*Spec);
			}
			else
			{
				const U{{PREFIX}}GameplayAbility* AbilityCDO = Cast<U{{PREFIX}}GameplayAbility>(Spec->Ability);
				if (AbilityCDO && AbilityCDO->GetActivationPolicy() == E{{PREFIX}}AbilityActivationPolicy::OnInputTriggered)
				{
					AbilitiesToActivate.AddUnique(Spec->Handle);
				}
			}
		}
	}

	// Activate together, so a press does not also arrive as an input event to the ability it started.
	for (const FGameplayAbilitySpecHandle& Handle : AbilitiesToActivate)
	{
		TryActivateAbility(Handle);
	}

	for (const FGameplayAbilitySpecHandle& Handle : InputReleasedSpecHandles)
	{
		if (FGameplayAbilitySpec* Spec = FindAbilitySpecFromHandle(Handle))
		{
			Spec->InputPressed = false;
			if (Spec->IsActive())
			{
				AbilitySpecInputReleased(*Spec);
			}
		}
	}

	InputPressedSpecHandles.Reset();
	InputReleasedSpecHandles.Reset();
}

void U{{PREFIX}}AbilitySystemComponent::ClearAbilityInput()
{
	InputPressedSpecHandles.Reset();
	InputReleasedSpecHandles.Reset();
	InputHeldSpecHandles.Reset();
}

void U{{PREFIX}}AbilitySystemComponent::NotifyAbilityActivated(const FGameplayAbilitySpecHandle Handle, UGameplayAbility* Ability)
{
	Super::NotifyAbilityActivated(Handle, Ability);

	if (U{{PREFIX}}GameplayAbility* AbilityInstance = Cast<U{{PREFIX}}GameplayAbility>(Ability))
	{
		AddAbilityToActivationGroup(AbilityInstance->GetActivationGroup(), AbilityInstance);
	}
}

void U{{PREFIX}}AbilitySystemComponent::NotifyAbilityEnded(FGameplayAbilitySpecHandle Handle, UGameplayAbility* Ability, bool bWasCancelled)
{
	Super::NotifyAbilityEnded(Handle, Ability, bWasCancelled);

	if (U{{PREFIX}}GameplayAbility* AbilityInstance = Cast<U{{PREFIX}}GameplayAbility>(Ability))
	{
		RemoveAbilityFromActivationGroup(AbilityInstance->GetActivationGroup(), AbilityInstance);
	}
}

void U{{PREFIX}}AbilitySystemComponent::ApplyAbilityBlockAndCancelTags(const FGameplayTagContainer& AbilityTags, UGameplayAbility* RequestingAbility, bool bEnableBlockTags, const FGameplayTagContainer& BlockTags, bool bExecuteCancelTags, const FGameplayTagContainer& CancelTags)
{
	FGameplayTagContainer ModifiedBlockTags = BlockTags;
	FGameplayTagContainer ModifiedCancelTags = CancelTags;

	if (TagRelationshipMapping)
	{
		TagRelationshipMapping->GetAbilityTagsToBlockAndCancel(AbilityTags, &ModifiedBlockTags, &ModifiedCancelTags);
	}

	Super::ApplyAbilityBlockAndCancelTags(AbilityTags, RequestingAbility, bEnableBlockTags, ModifiedBlockTags, bExecuteCancelTags, ModifiedCancelTags);
}

bool U{{PREFIX}}AbilitySystemComponent::IsActivationGroupBlocked(E{{PREFIX}}AbilityActivationGroup Group) const
{
	switch (Group)
	{
	case E{{PREFIX}}AbilityActivationGroup::Independent:
		return false;
	case E{{PREFIX}}AbilityActivationGroup::Exclusive_Replaceable:
	case E{{PREFIX}}AbilityActivationGroup::Exclusive_Blocking:
		// Exclusive abilities are blocked only by a running blocking one.
		return ActivationGroupCounts[(uint8)E{{PREFIX}}AbilityActivationGroup::Exclusive_Blocking] > 0;
	default:
		checkf(false, TEXT("Unknown activation group %d"), (uint8)Group);
		return true;
	}
}

void U{{PREFIX}}AbilitySystemComponent::AddAbilityToActivationGroup(E{{PREFIX}}AbilityActivationGroup Group, U{{PREFIX}}GameplayAbility* Ability)
{
	check(Ability);
	check(ActivationGroupCounts[(uint8)Group] < INT32_MAX);

	ActivationGroupCounts[(uint8)Group]++;

	// A new exclusive ability replaces any running replaceable one.
	if (Group == E{{PREFIX}}AbilityActivationGroup::Exclusive_Replaceable || Group == E{{PREFIX}}AbilityActivationGroup::Exclusive_Blocking)
	{
		CancelActivationGroupAbilities(E{{PREFIX}}AbilityActivationGroup::Exclusive_Replaceable, Ability, /*bReplicateCancelAbility*/ false);
	}

	const int32 ExclusiveCount = ActivationGroupCounts[(uint8)E{{PREFIX}}AbilityActivationGroup::Exclusive_Replaceable] + ActivationGroupCounts[(uint8)E{{PREFIX}}AbilityActivationGroup::Exclusive_Blocking];
	if (!ensure(ExclusiveCount <= 1))
	{
		UE_LOG(Log{{PREFIX}}AbilitySystem, Error, TEXT("AddAbilityToActivationGroup: more than one exclusive ability is running (%s)."), *Ability->GetName());
	}
}

void U{{PREFIX}}AbilitySystemComponent::RemoveAbilityFromActivationGroup(E{{PREFIX}}AbilityActivationGroup Group, U{{PREFIX}}GameplayAbility* Ability)
{
	check(Ability);
	check(ActivationGroupCounts[(uint8)Group] > 0);
	ActivationGroupCounts[(uint8)Group]--;
}

void U{{PREFIX}}AbilitySystemComponent::CancelActivationGroupAbilities(E{{PREFIX}}AbilityActivationGroup Group, U{{PREFIX}}GameplayAbility* IgnoreAbility, bool bReplicateCancelAbility)
{
	CancelAbilitiesByFunc([Group, IgnoreAbility](const U{{PREFIX}}GameplayAbility* Ability, FGameplayAbilitySpecHandle)
	{
		return Ability->GetActivationGroup() == Group && Ability != IgnoreAbility;
	}, bReplicateCancelAbility);
}

void U{{PREFIX}}AbilitySystemComponent::SetTagRelationshipMapping(U{{PREFIX}}AbilityTagRelationshipMapping* NewMapping)
{
	TagRelationshipMapping = NewMapping;
}

void U{{PREFIX}}AbilitySystemComponent::GetAdditionalActivationTagRequirements(const FGameplayTagContainer& AbilityTags, FGameplayTagContainer& OutActivationRequired, FGameplayTagContainer& OutActivationBlocked) const
{
	if (TagRelationshipMapping)
	{
		TagRelationshipMapping->GetRequiredAndBlockedActivationTags(AbilityTags, &OutActivationRequired, &OutActivationBlocked);
	}
}
