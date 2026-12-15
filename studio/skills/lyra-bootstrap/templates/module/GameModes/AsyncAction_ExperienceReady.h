// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Kismet/BlueprintAsyncActionBase.h"

#include "AsyncAction_ExperienceReady.generated.h"

class AGameStateBase;
class U{{PREFIX}}ExperienceDefinition;
class UWorld;

DECLARE_DYNAMIC_MULTICAST_DELEGATE(FExperienceReadyAsyncDelegate);

/** Blueprint node that fires once the experience has loaded (always at least one tick later). */
UCLASS()
class {{MODULE_API}} UAsyncAction_ExperienceReady : public UBlueprintAsyncActionBase
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, meta = (WorldContext = "WorldContextObject", BlueprintInternalUseOnly = "true"))
	static UAsyncAction_ExperienceReady* WaitForExperienceReady(UObject* WorldContextObject);

	//~ Begin UBlueprintAsyncActionBase interface
	virtual void Activate() override;
	//~ End UBlueprintAsyncActionBase interface

	/** Fires when the experience is ready. */
	UPROPERTY(BlueprintAssignable)
	FExperienceReadyAsyncDelegate OnReady;

private:
	void HandleGameStateSet(AGameStateBase* GameState);
	void ListenToExperienceLoading(AGameStateBase* GameState);
	void HandleExperienceLoaded(const U{{PREFIX}}ExperienceDefinition* Experience);
	void BroadcastReady();

	TWeakObjectPtr<UWorld> WorldPtr;
};
