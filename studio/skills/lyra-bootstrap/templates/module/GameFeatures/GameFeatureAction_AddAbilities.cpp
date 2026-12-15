// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameFeatures/GameFeatureAction_AddAbilities.h"

#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"
#include "AbilitySystemGlobals.h"
#include "Abilities/GameplayAbility.h"
#include "AttributeSet.h"
#include "Components/GameFrameworkComponentManager.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Player/{{PREFIX}}PlayerState.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameFeatureAction_AddAbilities)

void UGameFeatureAction_AddAbilities::OnGameFeatureDeactivating(FGameFeatureDeactivatingContext& Context)
{
	Super::OnGameFeatureDeactivating(Context);

	if (FPerContextData* ActiveData = ContextData.Find(Context))
	{
		Reset(*ActiveData);
	}
	ContextData.Remove(Context);
}

void UGameFeatureAction_AddAbilities::AddToWorld(const FWorldContext& WorldContext, const FGameFeatureStateChangeContext& ChangeContext)
{
	UWorld* World = WorldContext.World();
	UGameInstance* GameInstance = WorldContext.OwningGameInstance;
	if (GameInstance == nullptr || World == nullptr || !World->IsGameWorld())
	{
		return;
	}

	UGameFrameworkComponentManager* ComponentManager = UGameInstance::GetSubsystem<UGameFrameworkComponentManager>(GameInstance);
	if (ComponentManager == nullptr)
	{
		return;
	}

	FPerContextData& ActiveData = ContextData.FindOrAdd(ChangeContext);
	for (int32 EntryIndex = 0; EntryIndex < AbilitiesList.Num(); ++EntryIndex)
	{
		const F{{PREFIX}}GameFeatureAbilitiesEntry& Entry = AbilitiesList[EntryIndex];
		if (Entry.ActorClass.IsNull())
		{
			continue;
		}

		ActiveData.ComponentRequests.Add(ComponentManager->AddExtensionHandler(Entry.ActorClass,
			UGameFrameworkComponentManager::FExtensionHandlerDelegate::CreateUObject(this, &ThisClass::HandleActorExtension, EntryIndex, ChangeContext)));
	}
}

void UGameFeatureAction_AddAbilities::Reset(FPerContextData& ActiveData)
{
	TArray<TWeakObjectPtr<AActor>> Actors;
	ActiveData.ActiveExtensions.GetKeys(Actors);
	for (const TWeakObjectPtr<AActor>& Actor : Actors)
	{
		if (Actor.IsValid())
		{
			RemoveActorAbilities(Actor.Get(), ActiveData);
		}
	}

	ActiveData.ActiveExtensions.Empty();
	ActiveData.ComponentRequests.Empty();
}

void UGameFeatureAction_AddAbilities::HandleActorExtension(AActor* Actor, FName EventName, int32 EntryIndex, FGameFeatureStateChangeContext ChangeContext)
{
	FPerContextData* ActiveData = ContextData.Find(ChangeContext);
	if (ActiveData == nullptr || !AbilitiesList.IsValidIndex(EntryIndex))
	{
		return;
	}

	if (EventName == UGameFrameworkComponentManager::NAME_ExtensionRemoved || EventName == UGameFrameworkComponentManager::NAME_ReceiverRemoved)
	{
		RemoveActorAbilities(Actor, *ActiveData);
	}
	else if (EventName == UGameFrameworkComponentManager::NAME_ExtensionAdded || EventName == A{{PREFIX}}PlayerState::NAME_{{PREFIX}}AbilityReady)
	{
		AddActorAbilities(Actor, AbilitiesList[EntryIndex], *ActiveData);
	}
}

void UGameFeatureAction_AddAbilities::AddActorAbilities(AActor* Actor, const F{{PREFIX}}GameFeatureAbilitiesEntry& AbilitiesEntry, FPerContextData& ActiveData)
{
	check(Actor);
	if (!Actor->HasAuthority() || ActiveData.ActiveExtensions.Contains(Actor))
	{
		return;
	}

	UAbilitySystemComponent* ASC = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(Actor);
	if (ASC == nullptr)
	{
		UE_LOG(Log{{PREFIX}}AbilitySystem, Error, TEXT("AddAbilities: %s has no ability system component; grant to the player state class instead."), *Actor->GetPathName());
		return;
	}

	FActorExtensions Added;

	for (const F{{PREFIX}}AbilityGrant& Ability : AbilitiesEntry.GrantedAbilities)
	{
		if (TSubclassOf<UGameplayAbility> AbilityClass = Ability.AbilityType.LoadSynchronous())
		{
			Added.Abilities.Add(ASC->GiveAbility(FGameplayAbilitySpec(AbilityClass)));
		}
	}

	for (const F{{PREFIX}}AttributeSetGrant& Attributes : AbilitiesEntry.GrantedAttributes)
	{
		if (TSubclassOf<UAttributeSet> SetClass = Attributes.AttributeSetType.LoadSynchronous())
		{
			UAttributeSet* NewSet = NewObject<UAttributeSet>(ASC->GetOwner(), SetClass);
			ASC->AddAttributeSetSubobject(NewSet);
			Added.Attributes.Add(NewSet);
		}
	}

	if (U{{PREFIX}}AbilitySystemComponent* TypedASC = Cast<U{{PREFIX}}AbilitySystemComponent>(ASC))
	{
		for (const TSoftObjectPtr<const U{{PREFIX}}AbilitySet>& SetPtr : AbilitiesEntry.GrantedAbilitySets)
		{
			if (const U{{PREFIX}}AbilitySet* Set = SetPtr.LoadSynchronous())
			{
				Set->GiveToAbilitySystem(TypedASC, &Added.AbilitySetHandles.AddDefaulted_GetRef());
			}
		}
	}

	ActiveData.ActiveExtensions.Add(Actor, MoveTemp(Added));
}

void UGameFeatureAction_AddAbilities::RemoveActorAbilities(AActor* Actor, FPerContextData& ActiveData)
{
	FActorExtensions* Extensions = ActiveData.ActiveExtensions.Find(Actor);
	if (Extensions == nullptr)
	{
		return;
	}

	if (UAbilitySystemComponent* ASC = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(Actor))
	{
		for (const TWeakObjectPtr<UAttributeSet>& Set : Extensions->Attributes)
		{
			if (Set.IsValid())
			{
				ASC->RemoveSpawnedAttribute(Set.Get());
			}
		}

		// Let running abilities finish; they are removed when they end.
		for (const FGameplayAbilitySpecHandle& Handle : Extensions->Abilities)
		{
			ASC->SetRemoveAbilityOnEnd(Handle);
		}

		if (U{{PREFIX}}AbilitySystemComponent* TypedASC = Cast<U{{PREFIX}}AbilitySystemComponent>(ASC))
		{
			for (F{{PREFIX}}AbilitySet_GrantedHandles& Handles : Extensions->AbilitySetHandles)
			{
				Handles.TakeFromAbilitySystem(TypedASC);
			}
		}
	}

	ActiveData.ActiveExtensions.Remove(Actor);
}
