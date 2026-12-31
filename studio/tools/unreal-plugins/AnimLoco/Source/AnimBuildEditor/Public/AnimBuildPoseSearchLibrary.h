// Python / Blueprint / MCP Toolset access to PoseSearch Schema and Database internals in UE 5.8:
// schema channel inspection, database animation list & index build, and search index query probing.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "PoseSearch/PoseSearchDatabase.h"
#include "PoseSearch/PoseSearchFeatureChannel_Curve.h"
#include "AnimBuildPoseSearchLibrary.generated.h"

class USkeleton;
class UPoseSearchSchema;

UCLASS()
class ANIMBUILDEDITOR_API UAnimBuildPoseSearchLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Creates a schema asset for a skeleton. The editor factory only creates one after a skeleton-picker dialog,
	 * which an unattended editor answers with cancel. Returns the existing asset if the path is taken.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static UPoseSearchSchema* CreateSchemaAsset(const FString& PackagePath, const FString& AssetName, USkeleton* Skeleton);

	/**
	 * Adds a UPoseSearchFeatureChannel_Curve to Schema and finalizes the schema
	 * so FinalizedChannels and SchemaCardinality are rebuilt before saving.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static UPoseSearchFeatureChannel_Curve* AddSchemaCurveChannel(
		UPoseSearchSchema* Schema,
		FName CurveName,
		float Weight = 1.0f,
		float SampleTimeOffset = 0.0f,
		bool bUseCharacterPose = false,
		FName NormalizationGroup = NAME_None);

	/**
	 * Clears channels from Schema (all channels when ChannelClass is null, or only channels
	 * matching ChannelClass) and finalizes the schema. Returns how many channels were removed.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PoseSearch")
	static int32 ClearSchemaChannels(UPoseSearchSchema* Schema, UClass* ChannelClass = nullptr);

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

	/** Dumps a UPoseSearchSchema (SampleRate, Skeletons, MirrorDataTable, Channels & SubChannels) to JSON. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|PoseSearch")
	static FString DumpSchemaToJson(const FString& SchemaAssetPath);

	/** Dumps a UPoseSearchDatabase (Schema, CostBiases, PoseSearchMode, IndexStats, AnimationEntries) to JSON. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|PoseSearch")
	static FString DumpDatabaseToJson(const FString& DatabaseAssetPath, bool bIncludeAllEntries = false);

	/**
	 * Probes an indexed UPoseSearchDatabase: inspects indexed pose slices per animation asset,
	 * average/max speeds and accelerations, and optionally filters or scores candidate poses.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|PoseSearch")
	static FString ProbeDatabaseToJson(const FString& DatabaseAssetPath, const FString& FilterOrPreset = TEXT(""), int32 TopN = 10);
};
