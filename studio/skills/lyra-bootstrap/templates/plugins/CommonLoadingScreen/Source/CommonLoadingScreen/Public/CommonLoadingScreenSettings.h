// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DeveloperSettings.h"
#include "UObject/SoftObjectPath.h"

#include "CommonLoadingScreenSettings.generated.h"

/** Project Settings → Game → Common Loading Screen. */
UCLASS(MinimalAPI, Config = Game, DefaultConfig, meta = (DisplayName = "Common Loading Screen"))
class UCommonLoadingScreenSettings : public UDeveloperSettings
{
	GENERATED_BODY()

public:
	/** The widget shown while loading. */
	UPROPERTY(Config, EditAnywhere, Category = Display, meta = (MetaClass = "/Script/UMG.UserWidget"))
	FSoftClassPath LoadingScreenWidget;

	/** Z-order of the loading screen in the viewport. */
	UPROPERTY(Config, EditAnywhere, Category = Display)
	int32 LoadingScreenZOrder = 10000;

	/** Seconds to keep the screen up after loading finishes, so textures can stream in. */
	UPROPERTY(Config, EditAnywhere, Category = Configuration, meta = (ForceUnits = s))
	float HoldLoadingScreenAdditionalSecs = 2.0f;

	/** Also hold the screen for HoldLoadingScreenAdditionalSecs in the editor (usually off for fast PIE). */
	UPROPERTY(Config, EditAnywhere, Category = Configuration)
	bool bHoldLoadingScreenAdditionalSecsEvenInEditor = false;

	/** Show the loading screen in PIE at all. */
	UPROPERTY(Config, EditAnywhere, Category = Configuration)
	bool bShowLoadingScreenInEditor = true;

	/** Log why the screen is shown or hidden whenever the reason changes. */
	UPROPERTY(Config, EditAnywhere, Category = Debugging)
	bool bLogLoadingScreenReasonChanges = true;
};
