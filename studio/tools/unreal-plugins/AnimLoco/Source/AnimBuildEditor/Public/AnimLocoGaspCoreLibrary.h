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

	/** Binds an AnimGraph node FMemberReference function slot (InitialUpdateFunction, BecomeRelevantFunction, UpdateFunction, OnMotionMatchingStateUpdatedFunction). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|AnimGraph")
	static FString SetAnimNodeFunctionBinding(const FString& RequestJson);

	/** Binds a real UAnimGraphNodeBinding_Base PropertyAccess entry (variable or pure function path) onto an AnimGraph node pin. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|PropertyAccess")
	static FString BindPropertyAccessPath(const FString& RequestJson);

	/** Creates a UK2Node_InputKey event node for a conflict-free FKey name (never F1-F12/Tilde/Escape). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|K2")
	static FString AddInputKeyEventNode(const FString& RequestJson);

	/** Returns metadata (name, nodes, input/root node IDs) for a node's nested BoundGraph (e.g. BlendStack Sample graph). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|AnimGraph")
	static FString GetNodeBoundGraphInfo(const FString& RequestJson);

	/** Creates a UK2Node_CallFunction bound directly to ClassPath::FunctionName, bypassing string-search discovery. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|K2")
	static FString AddK2CallFunctionNode(const FString& RequestJson);

	/** Creates a UK2Node_VariableGet or UK2Node_VariableSet referencing a self-member or optional external class_path member variable. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|K2")
	static FString AddK2VariableNode(const FString& RequestJson);

	/** Splits a struct pin in place via UEdGraphSchema_K2::SplitPin (works for structs like FPoseSearchBlueprintResult). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|K2")
	static FString SplitK2Pin(const FString& RequestJson);

	/** Creates a UK2Node_BreakStruct bound directly to struct_path (e.g. /Script/PoseSearch.PoseSearchBlueprintResult). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|K2")
	static FString AddK2BreakStructNode(const FString& RequestJson);

	/** Configures a Blueprint function graph's entry metadata (bThreadSafe, pure/const flags) and parameter const/ref flags. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|K2")
	static FString ConfigureK2FunctionSignature(const FString& RequestJson);

	/** Adds or updates a node's FName Tag (e.g. PoseHistory, OffsetRoot, MMBlendStackInput). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|GASP|AnimGraph")
	static FString SetAnimNodeTag(const FString& RequestJson);
};
