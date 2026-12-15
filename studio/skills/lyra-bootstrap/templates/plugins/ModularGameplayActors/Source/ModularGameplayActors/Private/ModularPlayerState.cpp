// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "ModularPlayerState.h"

#include "Components/GameFrameworkComponentManager.h"
#include "Components/PlayerStateComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ModularPlayerState)

AModularPlayerState::AModularPlayerState(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

void AModularPlayerState::PreInitializeComponents()
{
	Super::PreInitializeComponents();
	UGameFrameworkComponentManager::AddGameFrameworkComponentReceiver(this);
}

void AModularPlayerState::BeginPlay()
{
	UGameFrameworkComponentManager::SendGameFrameworkComponentExtensionEvent(this, UGameFrameworkComponentManager::NAME_GameActorReady);
	Super::BeginPlay();
}

void AModularPlayerState::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UGameFrameworkComponentManager::RemoveGameFrameworkComponentReceiver(this);
	Super::EndPlay(EndPlayReason);
}

void AModularPlayerState::Reset()
{
	Super::Reset();

	TArray<UPlayerStateComponent*> StateComponents;
	GetComponents(StateComponents);
	for (UPlayerStateComponent* Component : StateComponents)
	{
		Component->Reset();
	}
}

void AModularPlayerState::CopyProperties(APlayerState* PlayerState)
{
	Super::CopyProperties(PlayerState);

	TArray<UPlayerStateComponent*> SourceComponents;
	GetComponents(SourceComponents);

	TArray<UPlayerStateComponent*> TargetComponents;
	PlayerState->GetComponents(TargetComponents);

	// Components added by the same GameFeature request share a class; pair them by class.
	for (UPlayerStateComponent* SourceComponent : SourceComponents)
	{
		for (UPlayerStateComponent* TargetComponent : TargetComponents)
		{
			if (TargetComponent->GetClass() == SourceComponent->GetClass())
			{
				SourceComponent->CopyProperties(TargetComponent);
				break;
			}
		}
	}
}
