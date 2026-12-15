// AnimGraph node settings, Pose Flow DAG tracing, BlueprintDumpTool C++ bridge, compilation diagnostics,
// and animation assets that UE 5.8 does not expose to Python scripting.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimBuildGraphLibrary.generated.h"

class UAnimSequence;
class USkeleton;

UCLASS()
class ANIMBUILDEDITOR_API UAnimBuildGraphLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static bool SetAlwaysDynamicProperties(UObject* AnimGraphNode, const TArray<FName>& Properties);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static FString BindPinToVariable(UObject* AnimGraphNode, FName PinName, FName VariableName);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static UObject* FindGraphNode(UObject* Blueprint, const FString& GraphName, const FString& NodeId);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static TArray<FString> DescribePins(UObject* GraphNode);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static bool ReconstructNode(UObject* GraphNode);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static bool SetCachedPoseName(UObject* SaveCachedPoseNode, const FString& CacheName);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static FString AddUseCachedPose(UObject* SaveCachedPoseNode, int32 X, int32 Y);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static TArray<UObject*> ListGraphNodes(UObject* Blueprint);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|AnimGraph")
	static FString DescribeNode(UObject* GraphNode, int32 MaxValueLength = 600);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PIE")
	static TArray<int32> SetPlayNetMode(int32 NetMode, int32 NumClients);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|PIE")
	static bool InjectKey(class APlayerController* PlayerController, FName Key, bool bPressed);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|BlendSpace")
	static UObject* CreateBlendSpace(const FString& PackagePath, const FString& AssetName, USkeleton* Skeleton,
	                                 const FString& AxisX, float XMin, float XMax, int32 XDivisions,
	                                 const FString& AxisY, float YMin, float YMax, int32 YDivisions,
	                                 const TArray<UAnimSequence*>& Samples, const TArray<float>& SampleX, const TArray<float>& SampleY,
	                                 float InterpolationTime);

	/**
	 * Walks the Pose Flow DAG backwards from OutputPose (AnimGraphNode_Root) through pose pins,
	 * UseCachedPose -> SaveCachedPose links, owned subgraphs (StateMachines / BlendStack), local LinkedAnimLayer graphs,
	 * and external LinkedAnimGraph InstanceClass AnimBlueprints, verifying Method §3.2 / §3.8 rules on true ancestor paths.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|AnimGraph")
	static FString TracePosePathToJson(const FString& AnimBlueprintPath, const FString& GraphName = TEXT("AnimGraph"));

	/**
	 * Drives BlueprintDumpTool's read-only DumpAnimBP / DumpBP console commands and returns a paginated JSON payload
	 * containing full StateMachine boolean transition rules, non-default FAnimNode_* struct properties, CDO diff overrides,
	 * component trees, and K2 execution chains.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|AnimGraph")
	static FString DumpWithBlueprintDumpToolToJson(
		const FString& AssetPath,
		const FString& CommandMode = TEXT("auto"),
		const FString& SectionFilter = TEXT(""),
		int32 Offset = 0,
		int32 MaxChars = 80000);

	/** Compiles a Blueprint / AnimBlueprint and returns a structured JSON report with status, error count, and messages. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|AnimGraph")
	static FString CompileBlueprintWithReportToJson(const FString& BlueprintAssetPath);
};
