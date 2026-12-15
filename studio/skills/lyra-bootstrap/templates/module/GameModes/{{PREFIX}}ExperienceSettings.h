// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DeveloperSettings.h"
#include "UObject/PrimaryAssetId.h"

#include "{{PREFIX}}ExperienceSettings.generated.h"

/** Project Settings → Game → {{PREFIX}} Experiences. Data-driven fallback for experience selection. */
UCLASS(Config = Game, DefaultConfig, meta = (DisplayName = "{{PREFIX}} Experiences"))
class {{MODULE_API}} U{{PREFIX}}ExperienceSettings : public UDeveloperSettings
{
	GENERATED_BODY()

public:
	/** Used when neither the URL (?Experience=), the command line (-Experience=) nor the map's world settings name one. */
	UPROPERTY(Config, EditAnywhere, Category = Experience, meta = (AllowedTypes = "{{PREFIX}}ExperienceDefinition"))
	FPrimaryAssetId DefaultExperience;

	//~ Begin UDeveloperSettings interface
	virtual FName GetCategoryName() const override { return TEXT("Game"); }
	//~ End UDeveloperSettings interface
};
