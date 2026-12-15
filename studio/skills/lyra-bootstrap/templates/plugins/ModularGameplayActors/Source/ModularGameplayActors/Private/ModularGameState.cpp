// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "ModularGameState.h"

#include "Components/GameFrameworkComponentManager.h"
#include "Components/GameStateComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(ModularGameState)

AModularGameStateBase::AModularGameStateBase(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

void AModularGameStateBase::PreInitializeComponents()
{
	Super::PreInitializeComponents();
	UGameFrameworkComponentManager::AddGameFrameworkComponentReceiver(this);
}

void AModularGameStateBase::BeginPlay()
{
	UGameFrameworkComponentManager::SendGameFrameworkComponentExtensionEvent(this, UGameFrameworkComponentManager::NAME_GameActorReady);
	Super::BeginPlay();
}

void AModularGameStateBase::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UGameFrameworkComponentManager::RemoveGameFrameworkComponentReceiver(this);
	Super::EndPlay(EndPlayReason);
}

AModularGameState::AModularGameState(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

void AModularGameState::PreInitializeComponents()
{
	Super::PreInitializeComponents();
	UGameFrameworkComponentManager::AddGameFrameworkComponentReceiver(this);
}

void AModularGameState::BeginPlay()
{
	UGameFrameworkComponentManager::SendGameFrameworkComponentExtensionEvent(this, UGameFrameworkComponentManager::NAME_GameActorReady);
	Super::BeginPlay();
}

void AModularGameState::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UGameFrameworkComponentManager::RemoveGameFrameworkComponentReceiver(this);
	Super::EndPlay(EndPlayReason);
}

void AModularGameState::HandleMatchHasStarted()
{
	Super::HandleMatchHasStarted();

	TArray<UGameStateComponent*> RuleComponents;
	GetComponents(RuleComponents);
	for (UGameStateComponent* Component : RuleComponents)
	{
		Component->HandleMatchHasStarted();
	}
}

void AModularGameState::HandleMatchHasEnded()
{
	Super::HandleMatchHasEnded();

	TArray<UGameStateComponent*> RuleComponents;
	GetComponents(RuleComponents);
	for (UGameStateComponent* Component : RuleComponents)
	{
		Component->HandleMatchHasEnded();
	}
}
