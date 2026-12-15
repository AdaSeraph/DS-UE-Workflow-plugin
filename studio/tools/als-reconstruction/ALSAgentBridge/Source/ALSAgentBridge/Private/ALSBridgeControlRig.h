// Control Rig (RigVM) export and build.
//
// Export: UE's own reconstruction command list for the asset (IControlRigEditorAssetInterface::GeneratePythonCommands:
// hierarchy, preview mesh, member variables, library functions and every graph's nodes, pin defaults and links, in
// dependency order) plus a structured model (graphs, nodes, pins with types and defaults, links) used for comparison.
// Build: the command list is replayed through the editor's Python runtime against a new Control Rig Blueprint created by
// UE's ControlRigBlueprintFactory; then Blueprint variable defaults are applied and the rig is compiled.

#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

class UBlueprint;
struct FALSBridgeResult;

namespace UE::ALSBridge::ControlRig
{
	bool IsControlRigBlueprint(const UBlueprint* Blueprint);
	bool IsControlRigBlueprintClass(const UClass* Class);

	/** Adds "rigvm_python" and "rigvm_model" to a Blueprint export. */
	void ExportControlRig(FALSBridgeResult& Result, UBlueprint* Blueprint, const TSharedRef<FJsonObject>& Json);

	/** Structured RigVM model (for comparison). */
	TSharedRef<FJsonObject> ExportRigVMModel(UBlueprint* Blueprint);

	UBlueprint* BuildControlRig(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report);
}
