// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Player/{{PREFIX}}PlayerState.h"

#include "AbilitySystem/{{PREFIX}}AbilitySet.h"
#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"
#include "Character/{{PREFIX}}PawnData.h"
#include "Components/GameFrameworkComponentManager.h"
#include "Engine/World.h"
#include "GameFramework/GameStateBase.h"
#include "GameModes/{{PREFIX}}ExperienceManagerComponent.h"
#include "GameModes/{{PREFIX}}GameMode.h"
#include "Net/UnrealNetwork.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}PlayerState)

const FName A{{PREFIX}}PlayerState::NAME_{{PREFIX}}AbilityReady("{{PREFIX}}AbilitiesReady");

A{{PREFIX}}PlayerState::A{{PREFIX}}PlayerState(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	AbilitySystemComponent = ObjectInitializer.CreateDefaultSubobject<U{{PREFIX}}AbilitySystemComponent>(this, TEXT("AbilitySystemComponent"));
	AbilitySystemComponent->SetIsReplicated(true);
	AbilitySystemComponent->SetReplicationMode(EGameplayEffectReplicationMode::Mixed);

	// The ASC lives here, so the player state must replicate as often as a pawn would.
	SetNetUpdateFrequency(100.0f);
}

UAbilitySystemComponent* A{{PREFIX}}PlayerState::GetAbilitySystemComponent() const
{
	return AbilitySystemComponent;
}

void A{{PREFIX}}PlayerState::PostInitializeComponents()
{
	Super::PostInitializeComponents();

	check(AbilitySystemComponent);
	AbilitySystemComponent->InitAbilityActorInfo(this, GetPawn());

	UWorld* World = GetWorld();
	if (World && World->IsGameWorld() && World->GetNetMode() != NM_Client)
	{
		AGameStateBase* GameState = World->GetGameState();
		U{{PREFIX}}ExperienceManagerComponent* ExperienceComponent = GameState ? GameState->FindComponentByClass<U{{PREFIX}}ExperienceManagerComponent>() : nullptr;
		if (ensureMsgf(ExperienceComponent, TEXT("The game state has no {{PREFIX}}ExperienceManagerComponent; is GameStateClass {{PREFIX}}GameState?")))
		{
			ExperienceComponent->CallOrRegister_OnExperienceLoaded(FOn{{PREFIX}}ExperienceLoaded::FDelegate::CreateUObject(this, &ThisClass::OnExperienceLoaded));
		}
	}
}

void A{{PREFIX}}PlayerState::OnExperienceLoaded(const U{{PREFIX}}ExperienceDefinition* CurrentExperience)
{
	if (A{{PREFIX}}GameMode* GameMode = GetWorld()->GetAuthGameMode<A{{PREFIX}}GameMode>())
	{
		if (const U{{PREFIX}}PawnData* NewPawnData = GameMode->GetPawnDataForController(GetOwningController()))
		{
			SetPawnData(NewPawnData);
		}
		else
		{
			UE_LOG(Log{{PREFIX}}, Error, TEXT("{{PREFIX}}PlayerState::OnExperienceLoaded: no PawnData for %s."), *GetNameSafe(this));
		}
	}
}

void A{{PREFIX}}PlayerState::SetPawnData(const U{{PREFIX}}PawnData* InPawnData)
{
	check(InPawnData);

	if (GetLocalRole() != ROLE_Authority)
	{
		return;
	}

	if (PawnData)
	{
		UE_LOG(Log{{PREFIX}}, Error, TEXT("Trying to set PawnData [%s] on player state [%s] that already has PawnData [%s]."), *GetNameSafe(InPawnData), *GetNameSafe(this), *GetNameSafe(PawnData));
		return;
	}

	PawnData = InPawnData;

	for (const U{{PREFIX}}AbilitySet* AbilitySet : PawnData->AbilitySets)
	{
		if (AbilitySet)
		{
			AbilitySet->GiveToAbilitySystem(AbilitySystemComponent, nullptr);
		}
	}

	UGameFrameworkComponentManager::SendGameFrameworkComponentExtensionEvent(this, NAME_{{PREFIX}}AbilityReady);
	ForceNetUpdate();
}

void A{{PREFIX}}PlayerState::OnRep_PawnData()
{
}

void A{{PREFIX}}PlayerState::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ThisClass, PawnData);
}
