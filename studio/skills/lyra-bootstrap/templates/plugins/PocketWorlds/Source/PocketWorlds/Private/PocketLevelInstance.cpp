// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "PocketLevelInstance.h"

#include "Engine/Level.h"
#include "Engine/LevelStreamingDynamic.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "PocketLevel.h"
#include "PocketLevelSystem.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(PocketLevelInstance)

bool UPocketLevelInstance::Initialize(ULocalPlayer* InLocalPlayer, UPocketLevel* InPocketLevel, const FVector& InSpawnPoint)
{
	LocalPlayer = InLocalPlayer;
	PocketLevel = InPocketLevel;
	World = GetOuterUPocketLevelSubsystem()->GetWorld();

	if (!World.IsValid() || PocketLevel->Level.IsNull())
	{
		return false;
	}

	// The name must be unique per player, and identical on server and client if ever replicated.
	const FString InstanceName = FString::Printf(TEXT("%s_Pocket_%d"), *PocketLevel->GetName(), LocalPlayer->GetUniqueID());

	bool bSuccess = false;
	StreamingPocketLevel = ULevelStreamingDynamic::LoadLevelInstanceBySoftObjectPtr(
		World.Get(), PocketLevel->Level, InSpawnPoint, FRotator::ZeroRotator, bSuccess, InstanceName);

	if (!bSuccess || StreamingPocketLevel == nullptr)
	{
		StreamingPocketLevel = nullptr;
		return false;
	}

	StreamingPocketLevel->OnLevelLoaded.AddUniqueDynamic(this, &ThisClass::HandlePocketLevelLoaded);
	StreamingPocketLevel->OnLevelShown.AddUniqueDynamic(this, &ThisClass::HandlePocketLevelShown);
	return true;
}

void UPocketLevelInstance::StreamIn()
{
	if (StreamingPocketLevel)
	{
		StreamingPocketLevel->SetShouldBeLoaded(true);
		StreamingPocketLevel->SetShouldBeVisible(true);
	}
}

void UPocketLevelInstance::StreamOut()
{
	if (StreamingPocketLevel)
	{
		StreamingPocketLevel->SetShouldBeVisible(false);
	}
}

bool UPocketLevelInstance::IsReady() const
{
	return StreamingPocketLevel && StreamingPocketLevel->IsLevelLoaded() && StreamingPocketLevel->IsLevelVisible();
}

FDelegateHandle UPocketLevelInstance::AddReadyCallback(FPocketLevelInstanceEvent::FDelegate Callback)
{
	if (IsReady())
	{
		Callback.ExecuteIfBound(this);
	}
	return OnReadyEvent.Add(Callback);
}

void UPocketLevelInstance::RemoveReadyCallback(FDelegateHandle CallbackToRemove)
{
	OnReadyEvent.Remove(CallbackToRemove);
}

void UPocketLevelInstance::HandlePocketLevelLoaded()
{
	// Actors in a pocket level belong to its player: give them the player's controller as owner,
	// so owner-only visibility and input routing work for previews.
	if (StreamingPocketLevel && LocalPlayer)
	{
		if (ULevel* LoadedLevel = StreamingPocketLevel->GetLoadedLevel())
		{
			if (APlayerController* PC = LocalPlayer->GetPlayerController(World.Get()))
			{
				for (AActor* Actor : LoadedLevel->Actors)
				{
					if (Actor)
					{
						Actor->SetOwner(PC);
					}
				}
			}
		}
	}
}

void UPocketLevelInstance::HandlePocketLevelShown()
{
	OnReadyEvent.Broadcast(this);
}

void UPocketLevelInstance::BeginDestroy()
{
	if (StreamingPocketLevel)
	{
		StreamingPocketLevel->OnLevelLoaded.RemoveAll(this);
		StreamingPocketLevel->OnLevelShown.RemoveAll(this);
		StreamingPocketLevel->SetIsRequestingUnloadAndRemoval(true);
		StreamingPocketLevel = nullptr;
	}
	Super::BeginDestroy();
}
