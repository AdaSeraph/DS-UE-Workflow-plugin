// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameModes/AsyncAction_ExperienceReady.h"

#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/GameStateBase.h"
#include "GameModes/{{PREFIX}}ExperienceManagerComponent.h"
#include "TimerManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AsyncAction_ExperienceReady)

UAsyncAction_ExperienceReady* UAsyncAction_ExperienceReady::WaitForExperienceReady(UObject* WorldContextObject)
{
	UAsyncAction_ExperienceReady* Action = nullptr;
	if (UWorld* World = GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull))
	{
		Action = NewObject<UAsyncAction_ExperienceReady>();
		Action->WorldPtr = World;
		Action->RegisterWithGameInstance(World);
	}
	return Action;
}

void UAsyncAction_ExperienceReady::Activate()
{
	UWorld* World = WorldPtr.Get();
	if (World == nullptr)
	{
		SetReadyToDestroy();
		return;
	}

	if (AGameStateBase* GameState = World->GetGameState())
	{
		ListenToExperienceLoading(GameState);
	}
	else
	{
		World->GameStateSetEvent.AddUObject(this, &ThisClass::HandleGameStateSet);
	}
}

void UAsyncAction_ExperienceReady::HandleGameStateSet(AGameStateBase* GameState)
{
	if (UWorld* World = WorldPtr.Get())
	{
		World->GameStateSetEvent.RemoveAll(this);
	}
	ListenToExperienceLoading(GameState);
}

void UAsyncAction_ExperienceReady::ListenToExperienceLoading(AGameStateBase* GameState)
{
	U{{PREFIX}}ExperienceManagerComponent* ExperienceComponent = GameState->FindComponentByClass<U{{PREFIX}}ExperienceManagerComponent>();
	if (ExperienceComponent == nullptr)
	{
		SetReadyToDestroy();
		return;
	}

	if (ExperienceComponent->IsExperienceLoaded())
	{
		// Never fire synchronously: callers expect to finish their own setup first.
		if (UWorld* World = WorldPtr.Get())
		{
			World->GetTimerManager().SetTimerForNextTick(FTimerDelegate::CreateUObject(this, &ThisClass::BroadcastReady));
		}
	}
	else
	{
		ExperienceComponent->CallOrRegister_OnExperienceLoaded(FOn{{PREFIX}}ExperienceLoaded::FDelegate::CreateUObject(this, &ThisClass::HandleExperienceLoaded));
	}
}

void UAsyncAction_ExperienceReady::HandleExperienceLoaded(const U{{PREFIX}}ExperienceDefinition* Experience)
{
	BroadcastReady();
}

void UAsyncAction_ExperienceReady::BroadcastReady()
{
	OnReady.Broadcast();
	SetReadyToDestroy();
}
