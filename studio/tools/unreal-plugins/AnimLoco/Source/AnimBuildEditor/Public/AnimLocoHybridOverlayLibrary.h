#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoHybridOverlayLibrary.generated.h"

/**
 * Editor-only bridge used by the Worker 05 GASPALS overlay toolset.
 *
 * The bridge intentionally exposes small JSON-shaped operations so the Python
 * ToolsetRegistry code remains independent of UE reflection details.  All
 * mutating calls are expected to be wrapped by the Python guarded_write
 * transaction and are limited by the caller to /Game/_AnimBuild/.
 */
UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoHybridOverlayLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|HybridOverlay")
	static FString CreateChildAnimBlueprint(
		const FString& ParentAnimBlueprintPath,
		const FString& PackagePath,
		const FString& AssetName,
		const FString& OverridesJson = TEXT("{}"));

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|HybridOverlay")
	static FString CreateChildAnimBlueprintAndSetOverrides(
		const FString& ParentAnimBlueprintPath,
		const FString& PackagePath,
		const FString& AssetName,
		const FString& OverridesJson = TEXT("{}"));

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|HybridOverlay")
	static FString DumpAnimBlueprintAssetOverrides(const FString& AnimBlueprintPath);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|HybridOverlay")
	static FString GetAnimBlueprintAssetOverrides(const FString& AnimBlueprintPath);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|HybridOverlay")
	static FString BuildNativeLayerBlendingABP(
		const FString& SkeletonPath,
		const FString& PackagePath,
		const FString& AssetName,
		const FString& ProfileJson = TEXT("{}"));

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|HybridOverlay")
	static FString CreateNativeLayerBlendingGraph(
		const FString& SkeletonPath,
		const FString& PackagePath,
		const FString& AssetName,
		const FString& ProfileJson = TEXT("{}"));

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|HybridOverlay")
	static FString BuildOverlayPoseABPFromSet(
		const FString& ParentAnimBlueprintPath,
		const FString& PackagePath,
		const FString& AssetName,
		const FString& OverlaySetJson = TEXT("{}"));

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|HybridOverlay")
	static FString CreateOverlayPoseAnimGraph(
		const FString& ParentAnimBlueprintPath,
		const FString& PackagePath,
		const FString& AssetName,
		const FString& OverlaySetJson = TEXT("{}"));
};
