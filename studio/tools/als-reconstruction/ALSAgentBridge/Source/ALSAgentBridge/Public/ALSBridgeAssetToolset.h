// MCP tools for asset lifecycle in a reconstruction target: create, save, reload from disk, delete (sandboxed).

#pragma once

#include "CoreMinimal.h"
#include "ALSBridgeTypes.h"
#include "ToolsetRegistry/ToolsetDefinition.h"

#include "ALSBridgeAssetToolset.generated.h"

/**
 * ALS reconstruction: asset lifecycle. Tools never raise; read Status/Issues of the result.
 * Deletion is restricted to /Game/ALSR and /Game/ALSR_Probe so input working copies and engine content cannot be removed.
 */
UCLASS(BlueprintType)
class UALSBridgeAssetToolset : public UToolsetDefinition
{
	GENERATED_BODY()

public:
	/**
	 * Creates an AnimBlueprint with a parent class and target skeleton (the stock create leaves the skeleton empty).
	 * @param PackagePath New asset package, e.g. /Game/ALSR/M1/AB_M1. Refuses to overwrite.
	 * @param ParentClass AnimInstance subclass path, e.g. /Script/Engine.AnimInstance or /Script/ALS.AlsAnimationInstance.
	 * @param TargetSkeleton Skeleton asset path.
	 * @param PreviewMesh Optional skeletal mesh path ("" for none).
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult CreateAnimBlueprint(const FString& PackagePath, const FString& ParentClass, const FString& TargetSkeleton, const FString& PreviewMesh);

	/**
	 * Saves packages to disk (dirty or not) and reports each file written.
	 * @param AssetPaths Asset or package paths.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult SaveAssets(const TArray<FString>& AssetPaths);

	/**
	 * Unloads packages and loads them again from disk, so later reads see exactly what was saved.
	 * Refuses dirty packages (save first) so no unsaved work is discarded.
	 * @param AssetPaths Asset or package paths.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ReloadAssets(const TArray<FString>& AssetPaths);

	/**
	 * Loads pipeline targets again from disk, discarding their unsaved in-memory changes, and reports every discarded
	 * package. Only for a dependency-cycle partner: its saved package is the state the pipeline built, while deleting
	 * and recreating its partner cleared the partner's old class from it in memory (the saved path resolves to the
	 * rebuilt class on load). Refuses levels and paths outside /Game/ALSR.
	 * @param AssetPaths Asset or package paths.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult DiscardAndReloadAssets(const TArray<FString>& AssetPaths);

	/**
	 * Deletes assets under /Game/ALSR or /Game/ALSR_Probe only. Other paths are refused.
	 * @param AssetPaths Asset or package paths.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult DeleteAssets(const TArray<FString>& AssetPaths);

	/**
	 * Lists every package dependency (hard and soft) of the packages under a folder, grouped by dependency root, so
	 * undeclared references (for example to /ALS/ content that is not a declared input) can be found.
	 * @param Folder Content folder, e.g. /Game/ALSR.
	 * @param OutputFile JSON file to write the full list to.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ScanDependencies(const FString& Folder, const FString& OutputFile);

	/**
	 * Closes the editor gracefully about one second after replying (so no package-restore prompt appears next launch).
	 * Refuses when packages have unsaved changes, unless bDiscardUnsaved is true (their dirty flags are then cleared).
	 * @param bDiscardUnsaved Discard unsaved changes instead of refusing.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult QuitEditor(bool bDiscardUnsaved);

	/**
	 * Identifies the bridge binary this editor loaded: module file path, its size and modification time, and the time
	 * this translation unit was compiled. Used to verify that a relaunched editor runs the intended build. Also reports
	 * the derived-data cache root the editor was started with (ddc_root; the pipeline builds only on a throwaway one).
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult GetBridgeInfo();

	/**
	 * Runs the editor's full landscape edit-layer update (ALandscape::ForceLayersFullUpdate: merge of the edit layers into
	 * the final heightmap, normals recomputed) on every landscape of the level open in the editor world. Saves nothing;
	 * the level's packages are left modified in memory (reload the level to discard). Data: landscapes updated, dirty
	 * packages.
	 * @param LevelPath  long package name of the level that must be the current editor world
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult UpdateLandscapeLayers(const FString& LevelPath);

	/**
	 * Diagnostic: writes a RigVM asset's compiled program to OutputFile: the byte code, then every default literal and
	 * work-memory value (text, and the exact bytes of numeric values and plain math structs), to compare two projects'
	 * compiled rigs. Read-only.
	 * @param AssetPath   object path of a Control Rig (RigVM) Blueprint
	 * @param OutputFile  absolute path of the text file to write
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult DumpRigVM(const FString& AssetPath, const FString& OutputFile);

	/**
	 * Verification probe for deviation D-7 (read-only). Writes OutputFile (JSON): per USplineComponent template of each
	 * SplineOwners Blueprint its LastAuthority and 33 exact local-space samples along the spline; per user-defined
	 * struct whether property GUIDs are available, per member (VarName, VarGuid) the name resolved from the GUID and
	 * the GUID given for the name, and a tagged-serialization round trip of the default instance; the same round trip
	 * for DataOwner's class-default properties that use the structs. ForeignFile (the other project's OutputFile)
	 * reads that project's bytes into this project's types and compares.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ProbeEngineStamps(const TArray<FString>& SplineOwners, const TArray<FString>& StructPaths,
		const FString& DataOwner, const FString& ForeignFile, const FString& OutputFile);

	/** Writes each sound wave's imported PCM (16-bit) and a waves.json index to OutputDir (deviation D-11 evidence). */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ExportSoundWavePCM(const TArray<FString>& AssetPaths, const FString& OutputDir);

	/**
	 * Renders a MetaSound source offline (its own generator, no audio device output) Renders times with one integer
	 * parameter, each until the source finishes or MaxSeconds, as interleaved stereo float32 files in OutputDir
	 * (deviation D-11 evidence).
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult RenderMetaSound(const FString& AssetPath, const FString& IntParameterName, int32 IntParameterValue,
		int32 Renders, float MaxSeconds, const FString& OutputDir);

	/**
	 * Read-only: every landscape heightmap texture of a level (final and edit-layer roles): the source mips' SHA-1 and,
	 * optionally after rebuilding the platform data from the source (ForceRebuildPlatformData: derived data
	 * regeneration), the platform data mips' SHA-1 and whether each equals its source mip byte for byte (BGRA8). Writes
	 * OutputFile (deviation D-10 evidence: recorded texels survive derived data regeneration).
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ExportLandscapeHeightmapData(const FString& LevelPath, bool bForceRebuildPlatformData, const FString& OutputFile);

	/**
	 * Captures the editor world (LevelPath loaded if it is not the current one) through a transient scene capture
	 * (HDR scene color, no temporal or global-illumination features, manual exposure; bDirectLightOnly also turns off
	 * sky lighting, atmosphere, fog and clouds; ForcedLOD >= 0 renders meshes and the landscape at that LOD through r.ForceLOD, restored afterwards; -1 = engine choice; ShowFlags: extra show flags "Name=0,Name=1" for diagnosis, later entries override, an unknown name FAILs; bRecaptureSky: UWorld::UpdateAllSkyCaptures before capturing) after asset / shader compilation and texture streaming for the view (every texture of the level's primitives' materials and the landscape heightmaps forced fully resident; one not fully streamed in is a FAIL)
	 * have finished, with a fresh capture component and WarmupCaptures captures before the one written (so repeated
	 * calls give the same image; the caller checks that), and writes OutputBase.rgba32f (float RGBA) and OutputBase.png
	 * (alpha as rendered). Nothing is spawned or saved (deviation D-10 evidence).
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult CaptureView(const FString& LevelPath, const FVector& Location, const FRotator& Rotation, float FOVDegrees,
		int32 Width, int32 Height, int32 WarmupCaptures, bool bDirectLightOnly, int32 ForcedLOD, const FString& ShowFlags, bool bRecaptureSky, const FString& OutputBase);

	/**
	 * Removes working copies of former inputs from a pipeline target (an item the scope manifest now reconstructs, whose
	 * input copy bootstrap once installed). Only /ALS/ assets whose file is in this project's Plugins/ALS/Content, only in
	 * a project with Saved/ALSR/pipeline-state.json (a pipeline target, never the Reference project), never levels or
	 * Blueprints. The pipeline passes the list (pipeline.py retire-inputs). Data: removed files.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult RetireInputCopies(const TArray<FString>& AssetPaths);

	/**
	 * Strips ALS metadata from declared input working copies so nothing is inherited: skeletons lose curve metadata,
	 * slots, virtual bones, sockets, blend profiles and retarget modes; animations lose curves, notifies, sync markers,
	 * modifier user data and ALS settings. Keyframes are untouched. Other classes are reported and left unchanged.
	 * Does not save.
	 * @param AssetPaths Input working copies (never reconstructed assets).
	 * @param ReportFile JSON file receiving every removed item per asset.
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult SanitizeInputs(const TArray<FString>& AssetPaths, const FString& ReportFile);

	/**
	 * Applies project settings the way the Project Settings editor does: sets properties on the settings class default
	 * object and writes them to its Default*.ini (TryUpdateDefaultConfigFile). Data returns, per class, the values read
	 * back from the object and the config file written. Recipe: {"settings": [{"class": path, "props": {name: text}}]}.
	 * @param RecipeFile Project config recipe (JSON).
	 */
	UFUNCTION(meta = (AICallable), Category = "ALSAgentBridge")
	static FALSBridgeResult ApplyProjectSettings(const FString& RecipeFile);
};
