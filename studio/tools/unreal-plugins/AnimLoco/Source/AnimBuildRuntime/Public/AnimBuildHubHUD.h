#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "AnimBuildHubHUD.generated.h"

/** Minimal on-screen control and combo state display for the Studio hub. */
UCLASS()
class ANIMBUILDRUNTIME_API AAnimBuildHubHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;
};
