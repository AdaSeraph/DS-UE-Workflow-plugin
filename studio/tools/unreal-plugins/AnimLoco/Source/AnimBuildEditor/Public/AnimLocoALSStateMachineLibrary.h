#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoALSStateMachineLibrary.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoALSStateMachineLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|StateMachine")
	static FString CreateStateMachineToJson(const FString& AnimBlueprintPath, const FString& StateMachineName, int32 PosX = 0, int32 PosY = 0, const FString& GraphName = TEXT("AnimGraph"));
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|StateMachine")
	static FString AddStateOrConduitOrAliasToJson(const FString& AnimBlueprintPath, const FString& StateMachineName, const FString& NodeType, const FString& NodeName, const FString& SpecJson = TEXT("{}"));
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|StateMachine")
	static FString AddStateTransitionAndRuleToJson(const FString& AnimBlueprintPath, const FString& StateMachineName, const FString& SourceState, const FString& DestinationState, const FString& TransitionJson = TEXT("{}"));
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|StateMachine")
	static FString PopulateStatePoseGraphToJson(const FString& AnimBlueprintPath, const FString& StateMachineName, const FString& StateName, const FString& PoseGraphJson = TEXT("{}"));
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|Layering")
	static FString ConfigureLayeredBoneBlendToJson(const FString& AnimBlueprintPath, const FString& GraphName, const FString& NodeId, const FString& ConfigJson = TEXT("{}"));
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|Layering")
	static FString ConfigureSkeletalControlAndCurveNodesToJson(const FString& AnimBlueprintPath, const FString& GraphName, const FString& ConfigJson = TEXT("{}"));
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|Assets")
	static FString DuplicateAndAuthorAnimSequenceToJson(const FString& SourceSequencePath, const FString& TargetPath, const FString& RecipeJson = TEXT("{}"));
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|Assets")
	static FString CreateOrUpdateCurveAndDatatableToJson(const FString& PackagePath, const FString& AssetName, const FString& CurvesJson = TEXT("{}"), const FString& DataTableJson = TEXT("{}"));
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|Inspect")
	static FString DescribeAnimBlueprintToJson(const FString& AnimBlueprintPath);
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|Inspect")
	static FString ProbeStateMachineToJson(const FString& AnimBlueprintPath, const FString& StateMachineName);
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|ALS|Inspect")
	static FString SampleSequenceCurvesToJson(const FString& SequencePath, const FString& CurvePrefix = TEXT(""));
};
