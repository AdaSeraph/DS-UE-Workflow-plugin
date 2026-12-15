// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/EngineTypes.h"
#include "UObject/Object.h"

#include "PocketCapture.generated.h"

class AActor;
class UPocketCaptureSubsystem;
class USceneCaptureComponent2D;
class UTextureRenderTarget2D;
class UWorld;

/**
 * Renders a target actor (usually standing in a pocket level) into a render target for UI.
 * The view comes from the first camera component on the target, else the target's transform.
 * Subclass in Blueprint to frame shots; create instances through UPocketCaptureSubsystem.
 */
UCLASS(MinimalAPI, Within = PocketCaptureSubsystem, BlueprintType, Blueprintable)
class UPocketCapture : public UObject
{
	GENERATED_BODY()

public:
	POCKETWORLDS_API virtual void Initialize(UWorld* InWorld, int32 InRendererIndex);
	POCKETWORLDS_API virtual void Deinitialize();

	UFUNCTION(BlueprintCallable, Category = "Pocket Capture")
	POCKETWORLDS_API void SetRenderTargetSize(int32 Width, int32 Height);

	UFUNCTION(BlueprintCallable, Category = "Pocket Capture")
	POCKETWORLDS_API UTextureRenderTarget2D* GetOrCreateDiffuseRenderTarget();

	UFUNCTION(BlueprintCallable, Category = "Pocket Capture")
	POCKETWORLDS_API void SetCaptureTarget(AActor* InCaptureTarget);

	/** Renders the capture target into the diffuse render target. */
	UFUNCTION(BlueprintCallable, Category = "Pocket Capture")
	POCKETWORLDS_API void CaptureDiffuse();

	/** Frees the render target (e.g. while the UI is hidden); it is recreated on demand. */
	UFUNCTION(BlueprintCallable, Category = "Pocket Capture")
	POCKETWORLDS_API void ReleaseResources();

	UFUNCTION(BlueprintPure, Category = "Pocket Capture")
	int32 GetRendererIndex() const { return RendererIndex; }

	//~ Begin UObject interface
	virtual UWorld* GetWorld() const override { return PrivateWorld.Get(); }
	//~ End UObject interface

protected:
	UFUNCTION(BlueprintPure, Category = "Pocket Capture")
	POCKETWORLDS_API AActor* GetCaptureTarget() const { return CaptureTargetPtr.Get(); }

	/** Hook for subclasses to react when the target changes. */
	UFUNCTION(BlueprintNativeEvent, Category = "Pocket Capture")
	POCKETWORLDS_API void OnCaptureTargetChanged(AActor* InCaptureTarget);

	POCKETWORLDS_API bool CaptureScene(UTextureRenderTarget2D* InRenderTarget, AActor* InCaptureActor, ESceneCaptureSource InCaptureSource);

	TWeakObjectPtr<UWorld> PrivateWorld;
	int32 RendererIndex = INDEX_NONE;
	int32 SurfaceWidth = 256;
	int32 SurfaceHeight = 256;

	UPROPERTY(Transient)
	TObjectPtr<UTextureRenderTarget2D> DiffuseRT;

	UPROPERTY(Transient)
	TObjectPtr<USceneCaptureComponent2D> CaptureComponent;

	TWeakObjectPtr<AActor> CaptureTargetPtr;
};
