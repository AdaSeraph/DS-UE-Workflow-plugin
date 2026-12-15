// MCP tools that export assets to ALSR recipes and build assets from recipes.

#pragma once

#include "CoreMinimal.h"
#include "ALSBridgeTypes.h"
#include "ToolsetRegistry/ToolsetDefinition.h"

#include "ALSBridgeGraphToolset.generated.h"

/**
 * ALS reconstruction: recipe export and build ("alsr/1" format).
 * Export and build use the same format, so an export of a built asset can be compared with its recipe.
 */
UCLASS(BlueprintType)
class UALSBridgeGraphToolset : public UToolsetDefinition
{
	GENERATED_BODY()

public:
	/**
	 * Exports one asset (Blueprints: variables, interfaces, every graph with nodes, properties, pins, links and nested
	 * state-machine graphs, class defaults, components; other assets: non-default properties and subobjects).
	 * @param AssetPath Asset path.
	 * @param OutputFile JSON file to write.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ExportAsset(const FString& AssetPath, const FString& OutputFile);

	/**
	 * Exports several assets, one JSON file each (named after the package path) into OutputDir.
	 * @param AssetPaths Asset paths.
	 * @param OutputDir Folder to write into.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ExportAssets(const TArray<FString>& AssetPaths, const FString& OutputDir);

	/**
	 * Builds an asset from a recipe file. Blueprints (incl. AnimBlueprint / Anim Layer Interface) are created, filled and
	 * compiled. Other classes (data assets, curves, input, blend spaces, montages) are created; with recipe "mode": "apply"
	 * the recipe is applied to an existing input working copy instead (skeleton setup, sequence curves/notifies/markers/
	 * modifiers). Never overwrites in create mode. Does not save.
	 * @param RecipeFile Path of an alsr/1 recipe JSON file.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult BuildFromRecipe(const FString& RecipeFile);

	/**
	 * Compiles Blueprints and returns compiler errors and warnings.
	 * @param AssetPaths Blueprint asset paths.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult CompileBlueprints(const TArray<FString>& AssetPaths);
};
