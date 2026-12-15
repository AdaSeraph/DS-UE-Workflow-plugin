// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "LoadingProcessInterface.h"
#include "UObject/Object.h"

#include "LoadingProcessTask.generated.h"

/** A standalone loading reason: create one to hold the loading screen up, Unregister it to release. */
UCLASS(MinimalAPI, BlueprintType)
class ULoadingProcessTask : public UObject, public ILoadingProcessInterface
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "Loading Screen", meta = (WorldContext = "WorldContextObject"))
	static COMMONLOADINGSCREEN_API ULoadingProcessTask* CreateLoadingScreenProcessTask(UObject* WorldContextObject, const FString& ShowLoadingScreenReason);

	UFUNCTION(BlueprintCallable, Category = "Loading Screen")
	COMMONLOADINGSCREEN_API void Unregister();

	UFUNCTION(BlueprintCallable, Category = "Loading Screen")
	COMMONLOADINGSCREEN_API void SetShowLoadingScreenReason(const FString& InReason);

	//~ Begin ILoadingProcessInterface
	COMMONLOADINGSCREEN_API virtual bool ShouldShowLoadingScreen(FString& OutReason) const override;
	//~ End ILoadingProcessInterface

private:
	FString Reason;
};
