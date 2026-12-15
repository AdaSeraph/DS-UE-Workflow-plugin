// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Subsystems/WorldSubsystem.h"
#include "Templates/SubclassOf.h"

#include "PocketCaptureSubsystem.generated.h"

class UPocketCapture;

/** Owns the UPocketCapture renderers of one world. */
UCLASS(MinimalAPI)
class UPocketCaptureSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	/** Creates a renderer of PocketCaptureClass (UPocketCapture if null). */
	UFUNCTION(BlueprintCallable, Category = "Pocket Capture")
	POCKETWORLDS_API UPocketCapture* CreateThumbnailRenderer(TSubclassOf<UPocketCapture> PocketCaptureClass);

	UFUNCTION(BlueprintCallable, Category = "Pocket Capture")
	POCKETWORLDS_API void DestroyThumbnailRenderer(UPocketCapture* ThumbnailRenderer);

	//~ Begin USubsystem interface
	POCKETWORLDS_API virtual void Deinitialize() override;
	//~ End USubsystem interface

private:
	UPROPERTY()
	TArray<TObjectPtr<UPocketCapture>> ThumbnailRenderers;

	int32 NextRendererIndex = 0;
};
