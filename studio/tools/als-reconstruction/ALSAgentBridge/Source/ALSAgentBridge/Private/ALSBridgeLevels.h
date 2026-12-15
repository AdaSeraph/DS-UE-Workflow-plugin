// Levels: export of a world as evidence (actors with components and folders, level script Blueprint, landscape height
// data per edit layer) and reconstruction of a level from a normalized level recipe in the editor world, through the
// operations the level editor itself uses (new map, actor spawning, volume brushes, landscape import, save).

#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

class UObject;
class UPackage;
class UWorld;
struct FALSBridgeResult;

namespace UE::ALSBridge::Levels
{
	/** Generic property export of the world plus a "level" section: actor list (role, label, folder path, components
	 *  with creation method and attach parent), level script Blueprint, landscapes (settings, heights per edit layer). */
	TSharedRef<FJsonObject> ExportLevel(FALSBridgeResult& Result, UWorld* World);

	/** Builds the level named by Recipe.asset.path (refuses when it exists). Leaves it loaded as the editor world, saved. */
	UObject* BuildLevel(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report);

	/** The world package plus every external actor/object package of its persistent level that is loaded. */
	TArray<UPackage*> PackagesToSave(UWorld* World);

	/** Unloads the level if it is the editor world (opens a blank map), then reloads it from disk as the editor world. */
	bool ReloadLevel(FALSBridgeResult& Result, const FString& PackageName);

	/** If the level is the editor world, opens a blank map so it can be deleted; returns the on-disk external actor and
	 *  external object directories of the level (to be removed with the package). */
	TArray<FString> PrepareLevelDelete(const FString& PackageName);

	/** Unloads the level (and its external packages) from memory: opens a blank map if it is the editor world, and
	 *  unloads it if it was loaded as a plain asset. */
	void UnloadLevel(const FString& PackageName);

	/**
	 * If the editor world is a saved map, opens a blank map instead (unsaved load-time changes are discarded, never saved).
	 * Used before deleting or reloading other assets: actors placed in an open level (characters running AnimBPs with
	 * linked layers) are live instances, and tearing their classes down under them crashes the editor. Returns the map
	 * that was left, or an empty string.
	 */
	FString LeaveSavedEditorWorld();
}
