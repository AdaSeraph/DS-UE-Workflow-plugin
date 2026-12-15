// JSON-first editor bridge for the GASP core distillation workstream.
//
// The bridge keeps the MCP wire format stable while the Python toolset runs
// inside several UE 5.8 editor versions.  Every mutating entry point accepts a
// single JSON request and returns a JSON report.  Writes are guarded by
// UAnimLocoGuardLibrary and default to dry-run mode.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoGaspCoreLibrary.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoGaspCoreLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|Blueprint")
	static FString CreateBlueprintAsset(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|Blueprint")
	static FString ManageBlueprintVariables(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|Blueprint")
	static FString ManageSCSComponents(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|Blueprint")
	static FString CreateOrGetFunctionGraph(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|K2")
	static FString SpawnAndWireK2Nodes(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|AnimGraph")
	static FString CreateAnimGraphNode(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|AnimGraph")
	static FString WireAnimGraphPins(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|AnimGraph")
	static FString SetAnimNodeProperties(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|AnimGraph")
	static FString AuthorBlendStackSampleGraph(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|PropertyAccess")
	static FString BindPropertyAccessOnNode(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|PropertyAccess")
	static FString DumpPropertyAccessBindings(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|PoseSearch")
	static FString AuthorPoseSearchSchemaChannels(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|PoseSearch")
	static FString CreateOrUpdateNormalizationSet(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|PoseSearch")
	static FString UpdatePoseSearchDatabase(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|ControlRig")
	static FString DumpControlRigGraph(const FString& RequestJson);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|ControlRig")
	static FString BuildOrEditControlRig(const FString& RequestJson);
};
