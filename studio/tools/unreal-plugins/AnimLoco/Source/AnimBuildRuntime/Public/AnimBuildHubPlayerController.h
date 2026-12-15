#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "AnimBuildHubPlayerController.generated.h"

/** Player controller used by the AnimLoco Studio architecture playtest hub. */
UCLASS()
class ANIMBUILDRUNTIME_API AAnimBuildHubPlayerController : public APlayerController
{
	GENERATED_BODY()

protected:
	virtual void BeginPlay() override;
	virtual void SetupInputComponent() override;

private:
	void SelectGASP();
	void SelectALS();
	void SelectALSGASP();
};
