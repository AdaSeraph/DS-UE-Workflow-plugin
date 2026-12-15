// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "LoadingProcessTask.h"

#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "LoadingScreenManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(LoadingProcessTask)

ULoadingProcessTask* ULoadingProcessTask::CreateLoadingScreenProcessTask(UObject* WorldContextObject, const FString& ShowLoadingScreenReason)
{
	UWorld* World = GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull);
	UGameInstance* GameInstance = World ? World->GetGameInstance() : nullptr;
	ULoadingScreenManager* Manager = GameInstance ? GameInstance->GetSubsystem<ULoadingScreenManager>() : nullptr;
	if (Manager == nullptr)
	{
		return nullptr;
	}

	ULoadingProcessTask* NewTask = NewObject<ULoadingProcessTask>(Manager);
	NewTask->SetShowLoadingScreenReason(ShowLoadingScreenReason);
	Manager->RegisterLoadingProcessor(NewTask);
	return NewTask;
}

void ULoadingProcessTask::Unregister()
{
	if (ULoadingScreenManager* Manager = Cast<ULoadingScreenManager>(GetOuter()))
	{
		Manager->UnregisterLoadingProcessor(this);
	}
}

void ULoadingProcessTask::SetShowLoadingScreenReason(const FString& InReason)
{
	Reason = InReason;
}

bool ULoadingProcessTask::ShouldShowLoadingScreen(FString& OutReason) const
{
	OutReason = Reason;
	return true;
}
