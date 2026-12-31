// Editor-only clean-room asset synthesis, FBX batch import/export, material creation, and raw-input sanitization.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoCleanRoomLibrary.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoCleanRoomLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Create or update a clean opaque or translucent PBR UMaterial under PackagePath/AssetName. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static FString CreateCleanMaterial(
		const FString& PackagePath,
		const FString& AssetName,
		FLinearColor BaseColor = FLinearColor(0.6f, 0.6f, 0.6f, 1.0f),
		float Roughness = 0.55f,
		float Metallic = 0.0f,
		float Opacity = 1.0f);

	/**
	 * Build a real, visible, skinned USkeleton + USkeletalMesh from a JSON specification
	 * containing bones (name, parent, pos, rot) and mesh box parts bound rigidly to bones.
	 * PostProcessAnimBlueprint is strictly nullptr (zero hidden BP dependencies).
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static FString CreateSyntheticSkeletalAssetFromJson(const FString& SpecJson);

	/**
	 * Create or update a real UAnimSequence on an existing USkeleton from component-space
	 * bone transform tracks (converted cleanly to local-space via FTransform::GetRelativeTransform)
	 * written through IAnimationDataController at the requested sample rate.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static FString CreateOrUpdateAnimSequenceFromJson(const FString& SpecJson);

	/**
	 * Batch-import pure FBX files (SkeletalMesh, StaticMesh, or AnimSequence) cleanly into
	 * target content packages via UAssetImportTask + UFbxImportUI.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static FString ImportRawFbxBatch(const FString& BatchJson);

	/**
	 * Batch-export pure FBX files from source assets (SkeletalMesh, StaticMesh, or AnimSequence)
	 * without exporting any Blueprint, Chooser, PoseSearch, or BlendSpace assets.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static FString ExportFbxBatch(const FString& BatchJson);

	/**
	 * Strip PostProcessAnimBlueprint, non-engine AnimNotify / AnimNotifyState Blueprints,
	 * and editor-only AssetUserData (e.g., AnimModifiers) from a raw input asset.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static FString SanitizeRawAsset(const FString& AssetPath);

	/**
	 * Save a newly constructed UWorld or asset package cleanly to disk (never leaves dirty state).
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static bool SaveAssetPackage(const FString& PackagePath);

	/**
	 * Clean-room IK retargeting from FBX files or source UAnimSequences onto a target SkeletalMesh/Skeleton.
	 * Builds transient source/target IKRigs and IKRetargeter strictly in GetTransientPackage(), evaluates
	 * frame-by-frame via FIKRetargetProcessor, and writes pure UAnimSequence assets with zero IKRig/IKRetargeter references.
	 *
	 * RequestJson:
	 * {
	 *   "source_mesh_path": "/Game/.../SKM_Source",
	 *   "target_mesh_path": "/Game/.../SKM_Target",
	 *   "auto_align": true,
	 *   "items": [
	 *     {
	 *       "fbx_path": "D:/.../slide.fbx", // or "source_anim_path": "/Game/.../Anim"
	 *       "dest_path": "/Game/RawInputs/Human/ALS/Slide",
	 *       "dest_name": "ALS_Slide_Loop",
	 *       "root_motion": true,
	 *       "force_root_lock": false
	 *     }
	 *   ]
	 * }
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static FString RetargetAnimSequencesCleanRoom(const FString& RequestJson);

	/**
	 * Non-modal Editor-only PhysicsAsset generator for a SkeletalMesh using FPhysicsAssetUtils::CreateFromSkeletalMesh.
	 * Builds capsule rigid bodies and limited ragdoll constraints, tunes solver projection/mass conditioning/damping,
	 * optionally assigns the PhysicsAsset onto the SkeletalMesh, and saves the package cleanly to disk.
	 * Returns JSON: { ok, asset_path, package_path, skeletal_mesh, assigned_to_mesh, body_count, constraint_count, bodies, error? }.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|CleanRoom")
	static FString CreatePhysicsAsset(
		const FString& SkeletalMeshPath,
		const FString& TargetAssetPath,
		bool bAssignToMesh = false,
		float MinBoneSize = 15.0f,
		bool bDisableCollisionsByDefault = false);
};
