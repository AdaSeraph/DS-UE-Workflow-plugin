// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "AbilitySystem/Abilities/{{PREFIX}}GameplayAbility.h"

#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"
#include "AbilitySystemGlobals.h"
#include "GameFramework/Controller.h"
#include "GameFramework/Pawn.h"
#include "{{PREFIX}}GameplayTags.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}GameplayAbility)

U{{PREFIX}}GameplayAbility::U{{PREFIX}}GameplayAbility(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	ReplicationPolicy = EGameplayAbilityReplicationPolicy::ReplicateNo;
	InstancingPolicy = EGameplayAbilityInstancingPolicy::InstancedPerActor;
	NetExecutionPolicy = EGameplayAbilityNetExecutionPolicy::LocalPredicted;
	NetSecurityPolicy = EGameplayAbilityNetSecurityPolicy::ClientOrServer;

	ActivationPolicy = E{{PREFIX}}AbilityActivationPolicy::OnInputTriggered;
	ActivationGroup = E{{PREFIX}}AbilityActivationGroup::Independent;
}

U{{PREFIX}}AbilitySystemComponent* U{{PREFIX}}GameplayAbility::Get{{PREFIX}}AbilitySystemComponentFromActorInfo() const
{
	return CurrentActorInfo ? Cast<U{{PREFIX}}AbilitySystemComponent>(CurrentActorInfo->AbilitySystemComponent.Get()) : nullptr;
}

AController* U{{PREFIX}}GameplayAbility::GetControllerFromActorInfo() const
{
	if (CurrentActorInfo == nullptr)
	{
		return nullptr;
	}

	if (AController* PC = CurrentActorInfo->PlayerController.Get())
	{
		return PC;
	}

	// Walk the owner chain: the owner may be a pawn, a player state, or a controller.
	for (AActor* TestActor = CurrentActorInfo->OwnerActor.Get(); TestActor; TestActor = TestActor->GetOwner())
	{
		if (AController* Controller = Cast<AController>(TestActor))
		{
			return Controller;
		}
		if (const APawn* Pawn = Cast<APawn>(TestActor))
		{
			return Pawn->GetController();
		}
	}
	return nullptr;
}

void U{{PREFIX}}GameplayAbility::TryActivateAbilityOnSpawn(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec) const
{
	if (ActorInfo == nullptr || Spec.IsActive() || ActivationPolicy != E{{PREFIX}}AbilityActivationPolicy::OnSpawn)
	{
		return;
	}

	UAbilitySystemComponent* ASC = ActorInfo->AbilitySystemComponent.Get();
	const AActor* Avatar = ActorInfo->AvatarActor.Get();

	// Torn-off or dying avatars do not start passives.
	if (ASC && Avatar && !Avatar->GetTearOff() && Avatar->GetLifeSpan() <= 0.0f)
	{
		const bool bIsLocalExecution = NetExecutionPolicy == EGameplayAbilityNetExecutionPolicy::LocalPredicted || NetExecutionPolicy == EGameplayAbilityNetExecutionPolicy::LocalOnly;
		const bool bIsServerExecution = NetExecutionPolicy == EGameplayAbilityNetExecutionPolicy::ServerOnly || NetExecutionPolicy == EGameplayAbilityNetExecutionPolicy::ServerInitiated;

		const bool bClientShouldActivate = ActorInfo->IsLocallyControlled() && bIsLocalExecution;
		const bool bServerShouldActivate = ActorInfo->IsNetAuthority() && bIsServerExecution;
		if (bClientShouldActivate || bServerShouldActivate)
		{
			ASC->TryActivateAbility(Spec.Handle);
		}
	}
}

bool U{{PREFIX}}GameplayAbility::CanChangeActivationGroup(E{{PREFIX}}AbilityActivationGroup NewGroup) const
{
	if (!IsInstantiated() || !IsActive())
	{
		return false;
	}
	if (ActivationGroup == NewGroup)
	{
		return true;
	}

	const U{{PREFIX}}AbilitySystemComponent* ASC = Get{{PREFIX}}AbilitySystemComponentFromActorInfo();
	if (ASC == nullptr)
	{
		return false;
	}

	// Cannot leave the blocking slot if something else is still blocking, nor become
	// replaceable while it could not be cancelled.
	if (ActivationGroup != E{{PREFIX}}AbilityActivationGroup::Exclusive_Blocking && ASC->IsActivationGroupBlocked(NewGroup))
	{
		return false;
	}
	if (NewGroup == E{{PREFIX}}AbilityActivationGroup::Exclusive_Replaceable && !CanBeCanceled())
	{
		return false;
	}
	return true;
}

bool U{{PREFIX}}GameplayAbility::ChangeActivationGroup(E{{PREFIX}}AbilityActivationGroup NewGroup)
{
	if (!CanChangeActivationGroup(NewGroup))
	{
		return false;
	}

	if (ActivationGroup != NewGroup)
	{
		U{{PREFIX}}AbilitySystemComponent* ASC = Get{{PREFIX}}AbilitySystemComponentFromActorInfo();
		check(ASC);
		ASC->RemoveAbilityFromActivationGroup(ActivationGroup, this);
		ASC->AddAbilityToActivationGroup(NewGroup, this);
		ActivationGroup = NewGroup;
	}
	return true;
}

bool U{{PREFIX}}GameplayAbility::K2_CanChangeActivationGroup(E{{PREFIX}}AbilityActivationGroup NewGroup) const
{
	return CanChangeActivationGroup(NewGroup);
}

bool U{{PREFIX}}GameplayAbility::K2_ChangeActivationGroup(E{{PREFIX}}AbilityActivationGroup NewGroup)
{
	return ChangeActivationGroup(NewGroup);
}

bool U{{PREFIX}}GameplayAbility::CanActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo, const FGameplayTagContainer* SourceTags, const FGameplayTagContainer* TargetTags, FGameplayTagContainer* OptionalRelevantTags) const
{
	if (ActorInfo == nullptr || !ActorInfo->AbilitySystemComponent.IsValid())
	{
		return false;
	}

	if (!Super::CanActivateAbility(Handle, ActorInfo, SourceTags, TargetTags, OptionalRelevantTags))
	{
		return false;
	}

	const U{{PREFIX}}AbilitySystemComponent* ASC = Cast<U{{PREFIX}}AbilitySystemComponent>(ActorInfo->AbilitySystemComponent.Get());
	if (ASC && ASC->IsActivationGroupBlocked(ActivationGroup))
	{
		if (OptionalRelevantTags)
		{
			OptionalRelevantTags->AddTag({{PREFIX}}GameplayTags::Ability_ActivateFail_ActivationGroup);
		}
		return false;
	}
	return true;
}

void U{{PREFIX}}GameplayAbility::SetCanBeCanceled(bool bCanBeCanceled)
{
	// A replaceable ability must stay cancellable, or it would block the group it claims not to.
	if (!bCanBeCanceled && ActivationGroup == E{{PREFIX}}AbilityActivationGroup::Exclusive_Replaceable)
	{
		UE_LOG(Log{{PREFIX}}AbilitySystem, Error, TEXT("SetCanBeCanceled: %s is Exclusive_Replaceable and cannot block cancelling; change its activation group first."), *GetName());
		return;
	}
	Super::SetCanBeCanceled(bCanBeCanceled);
}

void U{{PREFIX}}GameplayAbility::OnGiveAbility(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec)
{
	Super::OnGiveAbility(ActorInfo, Spec);
	OnPawnAvatarSet();
	TryActivateAbilityOnSpawn(ActorInfo, Spec);
}

void U{{PREFIX}}GameplayAbility::OnPawnAvatarSet()
{
	K2_OnPawnAvatarSet();
}

bool U{{PREFIX}}GameplayAbility::DoesAbilitySatisfyTagRequirements(const UAbilitySystemComponent& AbilitySystemComponent, const FGameplayTagContainer* SourceTags, const FGameplayTagContainer* TargetTags, FGameplayTagContainer* OptionalRelevantTags) const
{
	// Same checks as the engine, plus the extra required/blocked tags from the tag relationship mapping.
	FGameplayTagContainer AllRequiredTags = ActivationRequiredTags;
	FGameplayTagContainer AllBlockedTags = ActivationBlockedTags;

	if (const U{{PREFIX}}AbilitySystemComponent* ASC = Cast<U{{PREFIX}}AbilitySystemComponent>(&AbilitySystemComponent))
	{
		ASC->GetAdditionalActivationTagRequirements(GetAssetTags(), AllRequiredTags, AllBlockedTags);
	}

	const FGameplayTag BlockedTag = UAbilitySystemGlobals::Get().ActivateFailTagsBlockedTag;
	const FGameplayTag MissingTag = UAbilitySystemGlobals::Get().ActivateFailTagsMissingTag;

	bool bBlocked = AbilitySystemComponent.AreAbilityTagsBlocked(GetAssetTags());
	if (AllBlockedTags.Num() > 0 || AllRequiredTags.Num() > 0)
	{
		FGameplayTagContainer OwnedTags;
		AbilitySystemComponent.GetOwnedGameplayTags(OwnedTags);
		bBlocked |= OwnedTags.HasAny(AllBlockedTags);
		if (!bBlocked && !OwnedTags.HasAll(AllRequiredTags))
		{
			if (OptionalRelevantTags && MissingTag.IsValid())
			{
				OptionalRelevantTags->AddTag(MissingTag);
			}
			return false;
		}
	}

	if (!bBlocked && SourceTags)
	{
		bBlocked = SourceBlockedTags.Num() > 0 && SourceTags->HasAny(SourceBlockedTags);
		if (!bBlocked && SourceRequiredTags.Num() > 0 && !SourceTags->HasAll(SourceRequiredTags))
		{
			if (OptionalRelevantTags && MissingTag.IsValid())
			{
				OptionalRelevantTags->AddTag(MissingTag);
			}
			return false;
		}
	}

	if (!bBlocked && TargetTags)
	{
		bBlocked = TargetBlockedTags.Num() > 0 && TargetTags->HasAny(TargetBlockedTags);
		if (!bBlocked && TargetRequiredTags.Num() > 0 && !TargetTags->HasAll(TargetRequiredTags))
		{
			if (OptionalRelevantTags && MissingTag.IsValid())
			{
				OptionalRelevantTags->AddTag(MissingTag);
			}
			return false;
		}
	}

	if (bBlocked)
	{
		if (OptionalRelevantTags && BlockedTag.IsValid())
		{
			OptionalRelevantTags->AddTag(BlockedTag);
		}
		return false;
	}
	return true;
}
