// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameFramework/WorldSettings.h"
#include "UObject/PrimaryAssetId.h"

#include "{{PREFIX}}WorldSettings.generated.h"

/** World settings that let a map name its default experience. */
UCLASS()
class {{MODULE_API}} A{{PREFIX}}WorldSettings : public AWorldSettings
{
	GENERATED_BODY()

public:
	A{{PREFIX}}WorldSettings(const FObjectInitializer& ObjectInitializer);

	/** The experience this map uses when the server is not told otherwise. */
	FPrimaryAssetId GetDefaultGameplayExperience() const { return DefaultGameplayExperience; }

protected:
	UPROPERTY(EditDefaultsOnly, Category = GameMode, meta = (AllowedTypes = "{{PREFIX}}ExperienceDefinition"))
	FPrimaryAssetId DefaultGameplayExperience;
};
