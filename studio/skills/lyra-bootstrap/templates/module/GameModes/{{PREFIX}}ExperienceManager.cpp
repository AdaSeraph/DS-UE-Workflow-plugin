// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameModes/{{PREFIX}}ExperienceManager.h"

#include "Engine/Engine.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}ExperienceManager)

void U{{PREFIX}}ExperienceManager::NotifyOfPluginActivation(const FString& PluginURL)
{
	if (GIsEditor && GEngine)
	{
		if (U{{PREFIX}}ExperienceManager* Manager = GEngine->GetEngineSubsystem<U{{PREFIX}}ExperienceManager>())
		{
			Manager->GameFeaturePluginRequestCountMap.FindOrAdd(PluginURL)++;
		}
	}
}

bool U{{PREFIX}}ExperienceManager::RequestToDeactivatePlugin(const FString& PluginURL)
{
	// Outside the editor only one world uses a plugin at a time.
	if (!GIsEditor || !GEngine)
	{
		return true;
	}

	U{{PREFIX}}ExperienceManager* Manager = GEngine->GetEngineSubsystem<U{{PREFIX}}ExperienceManager>();
	if (Manager == nullptr)
	{
		return true;
	}

	int32& Count = Manager->GameFeaturePluginRequestCountMap.FindOrAdd(PluginURL);
	Count = FMath::Max(Count - 1, 0);
	if (Count == 0)
	{
		Manager->GameFeaturePluginRequestCountMap.Remove(PluginURL);
		return true;
	}
	return false;
}
