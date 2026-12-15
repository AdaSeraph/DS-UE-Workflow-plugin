// Project 02 Traversal reflection and guarded notify helpers.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoTraversalLibrary.generated.h"

/**
 * Small editor-only bridge for Traversal assets.  The Python toolset owns the
 * high-level JSON contract while this class exposes the animation APIs that
 * are unavailable or inconsistent in the UE Python bindings.
 */
UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoTraversalLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Returns a complete reflection dump of animation notify events and payload properties. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Traversal")
	static FString DumpAnimNotifiesDetailed(const FString& AnimationAssetPath);

	/** Adds notify states from the project-02 JSON contract to an animation or montage. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Traversal")
	static FString AddTraversalNotifyStates(
		const FString& AnimationAssetPath,
		const FString& NotifySpecsJson,
		const FString& TrackName = TEXT("Traversal"),
		bool bReplaceTrack = true);

	/** Applies reflected properties to one notify object by event index. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Traversal")
	static FString SetTraversalNotifyProperties(
		const FString& AnimationAssetPath,
		int32 NotifyIndex,
		const FString& PropertiesJson);

	/** Builds a minimal OutputEnum Chooser used by Traversal authoring and rollback tests. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Traversal")
	static FString BuildOutputEnumChooser(
		const FString& PackagePath,
		const FString& AssetName,
		const FString& ContextClassPath,
		const FString& PropertyName,
		const FString& EnumPath,
		const FString& RowsJson);

	/** Builds a struct-context Chooser with an input enum column and asset rows. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Traversal")
	static FString BuildInputEnumChooser(
		const FString& PackagePath,
		const FString& AssetName,
		const FString& ContextStructPath,
		const FString& PropertyName,
		const FString& EnumPath,
		const FString& RowsJson);

	/** Evaluates the project-02 MovementChooserParams context at runtime. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Traversal")
	static UObject* EvaluateTraversalChooser(
		UObject* Chooser,
		uint8 ParkourAction,
		uint8 Gait,
		float ObstacleHeight,
		float ObstacleDepth,
		float Speed);
};
