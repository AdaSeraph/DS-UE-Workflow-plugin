// Builds and applies non-Blueprint ALSR recipes: data assets, curves, input assets, blend spaces, montages (create), and
// skeleton / animation metadata onto declared input working copies (apply). Also strips ALS metadata from inputs.

#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

class UObject;
class USkeleton;
class UAnimSequenceBase;
struct FALSBridgeResult;

namespace UE::ALSBridge::Assets
{
	/** mode "create" (default): new asset, refuses to overwrite. mode "apply": the asset must exist (an input working copy). */
	UObject* BuildAsset(FALSBridgeResult& Result, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report);

	/** Skeleton setup through ALS's own UAlsSkeletonUtility (curves, slots, virtual bones, sockets, blend profiles, retarget modes). */
	void ApplySkeleton(FALSBridgeResult& Result, USkeleton* Skeleton, const TSharedPtr<FJsonObject>& Recipe, const TSharedRef<FJsonObject>& Report);

	/** Float curves (with keys, flags, colour) from recipe.animation_data through the animation data controller. */
	void ApplyAnimationCurves(FALSBridgeResult& Result, UAnimSequenceBase* Animation, const TSharedPtr<FJsonObject>& AnimationData, const TSharedRef<FJsonObject>& Report);

	/** Removes ALS metadata from an input working copy and reports each removed item. */
	void SanitizeSkeleton(FALSBridgeResult& Result, USkeleton* Skeleton, const TSharedRef<FJsonObject>& Report);
	void SanitizeAnimation(FALSBridgeResult& Result, UAnimSequenceBase* Animation, const TSharedRef<FJsonObject>& Report);
}
