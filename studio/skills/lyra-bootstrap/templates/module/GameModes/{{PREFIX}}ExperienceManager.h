// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Subsystems/EngineSubsystem.h"

#include "{{PREFIX}}ExperienceManager.generated.h"

/**
 * Reference-counts GameFeature plugin activations across worlds, so that in the editor one PIE
 * client ending its session does not deactivate a plugin another client still uses.
 */
UCLASS(MinimalAPI)
class U{{PREFIX}}ExperienceManager : public UEngineSubsystem
{
	GENERATED_BODY()

public:
	/** Records that a world activated PluginURL. */
	static void NotifyOfPluginActivation(const FString& PluginURL);

	/** Records that a world is done with PluginURL; true when no world uses it any more. */
	static bool RequestToDeactivatePlugin(const FString& PluginURL);

private:
	TMap<FString, int32> GameFeaturePluginRequestCountMap;
};
