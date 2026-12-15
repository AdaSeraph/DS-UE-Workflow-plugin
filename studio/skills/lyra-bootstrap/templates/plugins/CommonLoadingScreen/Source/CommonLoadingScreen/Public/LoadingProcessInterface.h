// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "UObject/Interface.h"

#include "LoadingProcessInterface.generated.h"

/** Implemented by anything that can hold the loading screen up (the experience manager, a level loader...). */
UINTERFACE(MinimalAPI, BlueprintType)
class ULoadingProcessInterface : public UInterface
{
	GENERATED_BODY()
};

class ILoadingProcessInterface
{
	GENERATED_BODY()

public:
	/** True if TestObject implements the interface and currently wants the loading screen; fills OutReason. */
	static COMMONLOADINGSCREEN_API bool ShouldShowLoadingScreen(UObject* TestObject, FString& OutReason);

	/** Return true (and a human-readable reason) while this object is still loading. */
	virtual bool ShouldShowLoadingScreen(FString& OutReason) const
	{
		return false;
	}
};
