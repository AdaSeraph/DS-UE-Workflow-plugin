// Exports assets into the ALSR recipe format ("alsr/1"). The builder consumes the same format, so an export of a
// rebuilt asset can be compared with the recipe it was built from.

#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

class UBlueprint;
class UEdGraph;
class UEdGraphNode;
class UObject;
class UAnimSequenceBase;
struct FALSBridgeResult;

namespace UE::ALSBridge::Export
{
	/** Top-level: any asset. Blueprints get the full graph export; other assets a property export (+ type-specific parts). */
	TSharedRef<FJsonObject> ExportAsset(FALSBridgeResult& Result, UObject* Asset);

	TSharedRef<FJsonObject> ExportBlueprint(FALSBridgeResult& Result, UBlueprint* Blueprint);
	TSharedRef<FJsonObject> ExportGraph(FALSBridgeResult& Result, const UEdGraph* Graph, const FString& Role);
	TSharedRef<FJsonObject> ExportNode(FALSBridgeResult& Result, const UEdGraphNode* Node);

	/** Properties that differ from the class default object, plus instanced subobjects (not graphs) recursively. */
	TSharedRef<FJsonObject> ExportObjectProps(const UObject* Object);

	/** Data-model content of an animation that generic property export cannot see: float/transform curves with keys, frame rate, key count. */
	TSharedRef<FJsonObject> ExportAnimationData(const UAnimSequenceBase* Animation);
}
