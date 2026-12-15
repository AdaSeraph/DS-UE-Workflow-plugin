// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Character/{{PREFIX}}PawnExtensionComponent.h"

#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"
#include "Character/{{PREFIX}}PawnData.h"
#include "Components/GameFrameworkComponentManager.h"
#include "GameFramework/Controller.h"
#include "GameFramework/Pawn.h"
#include "Net/UnrealNetwork.h"
#include "{{PREFIX}}GameplayTags.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}PawnExtensionComponent)

const FName U{{PREFIX}}PawnExtensionComponent::NAME_ActorFeatureName("PawnExtension");

U{{PREFIX}}PawnExtensionComponent::U{{PREFIX}}PawnExtensionComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	PrimaryComponentTick.bStartWithTickEnabled = false;
	PrimaryComponentTick.bCanEverTick = false;
	SetIsReplicatedByDefault(true);

	PawnData = nullptr;
	AbilitySystemComponent = nullptr;
}

void U{{PREFIX}}PawnExtensionComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ThisClass, PawnData);
}

void U{{PREFIX}}PawnExtensionComponent::OnRegister()
{
	Super::OnRegister();

	const APawn* Pawn = GetPawn<APawn>();
	ensureAlwaysMsgf(Pawn != nullptr, TEXT("{{PREFIX}}PawnExtensionComponent on [%s] can only be added to Pawn actors."), *GetNameSafe(GetOwner()));

	TArray<UActorComponent*> PawnExtensionComponents;
	Pawn->GetComponents(U{{PREFIX}}PawnExtensionComponent::StaticClass(), PawnExtensionComponents);
	ensureAlwaysMsgf(PawnExtensionComponents.Num() == 1, TEXT("Only one {{PREFIX}}PawnExtensionComponent should exist on [%s]."), *GetNameSafe(GetOwner()));

	// Register now so components added later can see this feature.
	RegisterInitStateFeature();
}

void U{{PREFIX}}PawnExtensionComponent::BeginPlay()
{
	Super::BeginPlay();

	// Re-check whenever any feature on this pawn changes state.
	BindOnActorInitStateChanged(NAME_None, FGameplayTag(), false);

	ensure(TryToChangeInitState({{PREFIX}}GameplayTags::InitState_Spawned));
	CheckDefaultInitialization();
}

void U{{PREFIX}}PawnExtensionComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UninitializeAbilitySystem();
	UnregisterInitStateFeature();
	Super::EndPlay(EndPlayReason);
}

void U{{PREFIX}}PawnExtensionComponent::SetPawnData(const U{{PREFIX}}PawnData* InPawnData)
{
	check(InPawnData);

	APawn* Pawn = GetPawnChecked<APawn>();
	if (Pawn->GetLocalRole() != ROLE_Authority)
	{
		return;
	}

	if (PawnData)
	{
		UE_LOG(Log{{PREFIX}}, Error, TEXT("Trying to set PawnData [%s] on pawn [%s] that already has PawnData [%s]."), *GetNameSafe(InPawnData), *GetNameSafe(Pawn), *GetNameSafe(PawnData));
		return;
	}

	PawnData = InPawnData;
	Pawn->ForceNetUpdate();
	CheckDefaultInitialization();
}

void U{{PREFIX}}PawnExtensionComponent::OnRep_PawnData()
{
	CheckDefaultInitialization();
}

void U{{PREFIX}}PawnExtensionComponent::InitializeAbilitySystem(U{{PREFIX}}AbilitySystemComponent* InASC, AActor* InOwnerActor)
{
	check(InASC);
	check(InOwnerActor);

	if (AbilitySystemComponent == InASC)
	{
		return;
	}

	if (AbilitySystemComponent)
	{
		UninitializeAbilitySystem();
	}

	APawn* Pawn = GetPawnChecked<APawn>();
	AActor* ExistingAvatar = InASC->GetAvatarActor();

	UE_LOG(Log{{PREFIX}}, Verbose, TEXT("Setting up ASC [%s] on pawn [%s] owner [%s], existing avatar [%s]."), *GetNameSafe(InASC), *GetNameSafe(Pawn), *GetNameSafe(InOwnerActor), *GetNameSafe(ExistingAvatar));

	// A client may still hold the previous pawn as avatar (the server already switched); kick it off.
	if (ExistingAvatar != nullptr && ExistingAvatar != Pawn)
	{
		ensure(!ExistingAvatar->HasAuthority());
		if (U{{PREFIX}}PawnExtensionComponent* OtherExtension = FindPawnExtensionComponent(ExistingAvatar))
		{
			OtherExtension->UninitializeAbilitySystem();
		}
	}

	AbilitySystemComponent = InASC;
	AbilitySystemComponent->InitAbilityActorInfo(InOwnerActor, Pawn);

	if (ensure(PawnData))
	{
		InASC->SetTagRelationshipMapping(PawnData->TagRelationshipMapping);
	}

	OnAbilitySystemInitialized.Broadcast();
}

void U{{PREFIX}}PawnExtensionComponent::UninitializeAbilitySystem()
{
	if (AbilitySystemComponent == nullptr)
	{
		return;
	}

	// Only release the ASC if this pawn is still its avatar.
	if (AbilitySystemComponent->GetAvatarActor() == GetOwner())
	{
		AbilitySystemComponent->CancelAbilities(nullptr, nullptr);
		AbilitySystemComponent->ClearAbilityInput();
		AbilitySystemComponent->RemoveAllGameplayCues();

		if (AbilitySystemComponent->GetOwnerActor() != nullptr)
		{
			AbilitySystemComponent->SetAvatarActor(nullptr);
		}
		else
		{
			// The owner (player state) is gone: clear everything.
			AbilitySystemComponent->ClearActorInfo();
		}

		OnAbilitySystemUninitialized.Broadcast();
	}

	AbilitySystemComponent = nullptr;
}

void U{{PREFIX}}PawnExtensionComponent::HandleControllerChanged()
{
	if (AbilitySystemComponent && AbilitySystemComponent->GetAvatarActor() == GetPawnChecked<APawn>())
	{
		if (AbilitySystemComponent->GetOwnerActor() == nullptr)
		{
			UninitializeAbilitySystem();
		}
		else
		{
			AbilitySystemComponent->RefreshAbilityActorInfo();
		}
	}

	CheckDefaultInitialization();
}

void U{{PREFIX}}PawnExtensionComponent::HandlePlayerStateReplicated()
{
	CheckDefaultInitialization();
}

void U{{PREFIX}}PawnExtensionComponent::SetupPlayerInputComponent()
{
	CheckDefaultInitialization();
}

void U{{PREFIX}}PawnExtensionComponent::CheckDefaultInitialization()
{
	// Let every other feature advance first, then advance this one as far as it can.
	CheckDefaultInitializationForImplementers();

	static const TArray<FGameplayTag> StateChain = {
		{{PREFIX}}GameplayTags::InitState_Spawned,
		{{PREFIX}}GameplayTags::InitState_DataAvailable,
		{{PREFIX}}GameplayTags::InitState_DataInitialized,
		{{PREFIX}}GameplayTags::InitState_GameplayReady
	};
	ContinueInitStateChain(StateChain);
}

bool U{{PREFIX}}PawnExtensionComponent::CanChangeInitState(UGameFrameworkComponentManager* Manager, FGameplayTag CurrentState, FGameplayTag DesiredState) const
{
	check(Manager);

	APawn* Pawn = GetPawn<APawn>();
	if (!CurrentState.IsValid() && DesiredState == {{PREFIX}}GameplayTags::InitState_Spawned)
	{
		return Pawn != nullptr;
	}

	if (CurrentState == {{PREFIX}}GameplayTags::InitState_Spawned && DesiredState == {{PREFIX}}GameplayTags::InitState_DataAvailable)
	{
		if (!PawnData)
		{
			return false;
		}

		// Controlled pawns (on the server, or the owning client) need their controller.
		const bool bHasAuthority = Pawn->HasAuthority();
		const bool bIsLocallyControlled = Pawn->IsLocallyControlled();
		if ((bHasAuthority || bIsLocallyControlled) && !GetController<AController>())
		{
			return false;
		}
		return true;
	}

	if (CurrentState == {{PREFIX}}GameplayTags::InitState_DataAvailable && DesiredState == {{PREFIX}}GameplayTags::InitState_DataInitialized)
	{
		// Wait for every feature on the pawn to have its data.
		return Manager->HaveAllFeaturesReachedInitState(Pawn, {{PREFIX}}GameplayTags::InitState_DataAvailable);
	}

	if (CurrentState == {{PREFIX}}GameplayTags::InitState_DataInitialized && DesiredState == {{PREFIX}}GameplayTags::InitState_GameplayReady)
	{
		return true;
	}

	return false;
}

void U{{PREFIX}}PawnExtensionComponent::HandleChangeInitState(UGameFrameworkComponentManager* Manager, FGameplayTag CurrentState, FGameplayTag DesiredState)
{
	// Feature components (hero, health...) do their own work at DataInitialized.
}

void U{{PREFIX}}PawnExtensionComponent::OnActorInitStateChanged(const FActorInitStateChangedParams& Params)
{
	// Another feature reached DataAvailable: this one may now advance to DataInitialized.
	if (Params.FeatureName != NAME_ActorFeatureName && Params.FeatureState == {{PREFIX}}GameplayTags::InitState_DataAvailable)
	{
		CheckDefaultInitialization();
	}
}

void U{{PREFIX}}PawnExtensionComponent::OnAbilitySystemInitialized_RegisterAndCall(FSimpleMulticastDelegate::FDelegate Delegate)
{
	if (!OnAbilitySystemInitialized.IsBoundToObject(Delegate.GetUObject()))
	{
		OnAbilitySystemInitialized.Add(Delegate);
	}

	if (AbilitySystemComponent)
	{
		Delegate.Execute();
	}
}

void U{{PREFIX}}PawnExtensionComponent::OnAbilitySystemUninitialized_Register(FSimpleMulticastDelegate::FDelegate Delegate)
{
	if (!OnAbilitySystemUninitialized.IsBoundToObject(Delegate.GetUObject()))
	{
		OnAbilitySystemUninitialized.Add(Delegate);
	}
}
