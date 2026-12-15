// Builds assets from ALSR recipes ("alsr/1"), the format ALSBridgeExporter writes.

#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

class UBlueprint;
class UEdGraph;
struct FALSBridgeResult;

namespace UE::ALSBridge::Build
{
	/**
	 * Creates the Blueprint named by Recipe.asset.path (refuses when it already exists), then applies interfaces, variables,
	 * graphs (nodes, pins, links, nested state-machine/state/transition graphs), compiles, and applies class defaults.
	 * Report receives per-node results. Does not save.
	 */
	UBlueprint* BuildBlueprint(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report);

	/**
	 * Applies a Blueprint recipe (props, interfaces, variables, components, widget tree, graphs, class defaults) to a
	 * Blueprint that already exists, e.g. a level's script Blueprint, and compiles it.
	 */
	UBlueprint* PopulateBlueprint(FALSBridgeResult& Result, UBlueprint* Blueprint, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report);

	/** Builds the nodes/links of one recipe graph into an existing (possibly freshly created) graph. */
	void BuildGraphContents(FALSBridgeResult& Result, UEdGraph* Graph, const TSharedPtr<FJsonObject>& RecipeGraph, const TSharedRef<FJsonObject>& Report);

	/** Compiles and returns compiler errors/warnings as issues (errors -> FAIL). */
	bool CompileBlueprint(FALSBridgeResult& Result, UBlueprint* Blueprint, TArray<FString>& OutMessages);
}
