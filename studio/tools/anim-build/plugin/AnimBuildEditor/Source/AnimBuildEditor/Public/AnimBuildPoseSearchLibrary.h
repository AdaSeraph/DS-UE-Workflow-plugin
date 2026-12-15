// Python/Blueprint access to the parts of a PoseSearch database that UE 5.8 keeps C++-only:
// its animation list (DatabaseAnimationAssets, AddAnimationAsset) and its index build.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "PoseSearch/PoseSearchDatabase.h"
#include "AnimBuildPoseSearchLibrary.generated.h"

class USkeleton;
class UPoseSearchSchema;

UCLASS()
class ANIMBUILDEDITOR_API UAnimBuildPoseSearchLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	 * Creates a schema asset for a skeleton. The editor factory only creates one after a skeleton-picker dialog,
	 * which an unattended editor answers with cancel. Returns the existing asset if the path is taken.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static UPoseSearchSchema* CreateSchemaAsset(const FString& PackagePath, const FString& AssetName, USkeleton* Skeleton);

	/** Creates a database asset bound to a schema (same dialog problem as the schema factory). */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static UPoseSearchDatabase* CreateDatabaseAsset(const FString& PackagePath, const FString& AssetName, UPoseSearchSchema* Schema);

	/** Removes every animation entry from the database. Returns how many were removed. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static int32 ClearDatabaseAnimations(UPoseSearchDatabase* Database);

	/**
	 * Adds one animation entry (sequence, blend space, montage or composite).
	 * SamplingRange 0..0 samples the whole asset.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static bool AddDatabaseAnimation(UPoseSearchDatabase* Database, UObject* AnimAsset, EPoseSearchMirrorOption MirrorOption,
		bool bDisableReselection, float SamplingRangeMin, float SamplingRangeMax);

	/** Builds the search index and waits for it. Returns the number of indexed poses, or -1 if the build failed. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static int32 BuildDatabaseIndex(UPoseSearchDatabase* Database);

	/** One line per entry: "asset path|mirror option|enabled|disable reselection|range min|range max". */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static TArray<FString> DescribeDatabaseAnimations(const UPoseSearchDatabase* Database);
};
