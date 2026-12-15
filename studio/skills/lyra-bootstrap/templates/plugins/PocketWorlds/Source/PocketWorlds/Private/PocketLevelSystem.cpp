// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "PocketLevelSystem.h"

#include "Modules/ModuleManager.h"
#include "PocketLevel.h"
#include "PocketLevelInstance.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(PocketLevelSystem)

IMPLEMENT_MODULE(FDefaultModuleImpl, PocketWorlds)

UPocketLevelInstance* UPocketLevelSubsystem::GetOrCreatePocketLevelFor(ULocalPlayer* LocalPlayer, UPocketLevel* PocketLevel, FVector DesiredSpawnPoint)
{
	if (LocalPlayer == nullptr || PocketLevel == nullptr)
	{
		return nullptr;
	}

	// Stack instances along Z so each player's copy has its own space.
	FVector SpawnPoint = DesiredSpawnPoint;
	for (UPocketLevelInstance* Instance : PocketInstances)
	{
		if (Instance->GetLocalPlayer() == LocalPlayer && Instance->GetPocketLevel() == PocketLevel)
		{
			return Instance;
		}
		SpawnPoint.Z += Instance->GetPocketLevel()->Bounds.Z;
	}

	UPocketLevelInstance* NewInstance = NewObject<UPocketLevelInstance>(this);
	if (!NewInstance->Initialize(LocalPlayer, PocketLevel, SpawnPoint))
	{
		return nullptr;
	}

	PocketInstances.Add(NewInstance);
	return NewInstance;
}
