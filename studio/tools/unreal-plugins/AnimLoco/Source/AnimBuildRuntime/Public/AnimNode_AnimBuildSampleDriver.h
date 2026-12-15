// Drives GASP's per-sample warping chain inside a Motion Matching / Blend Stack node's sample graph.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimNodeBase.h"
#include "AnimNode_AnimBuildSampleDriver.generated.h"

class UScriptStruct;

/**
 * GASP's ABP_SandboxCharacter runs, inside each blend-stack sample (its Motion Matching node's sample graph),
 * Orientation Warping (alpha = the sample clip's Enable_OrientationWarping curve, direction = the last non-zero
 * velocity) -> Reset Root -> Steering (target = the desired facing, the clip and its time) and binds those pins from
 * the sample's Blend Stack Input. This node, placed last in the sample graph, does the binding in C++: each update it
 * walks its input chain down to the Blend Stack Input, reads the sample's clip and time from its player, and writes the
 * warping and steering nodes it passed. The facing and the velocity come from UAnimBuildMotionMatchingAnimInstance.
 */
USTRUCT(BlueprintInternalUseOnly)
struct ANIMBUILDRUNTIME_API FAnimNode_AnimBuildSampleDriver : public FAnimNode_Base
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = Links)
	FPoseLink Source;

	/** The per-clip curve gating orientation warping (GASP: on straight stretches only). */
	UPROPERTY(EditAnywhere, Category = Settings)
	FName OrientationWarpingCurve = TEXT("Enable_OrientationWarping");

	/** Orientation warping alpha when the clip has no such curve (GASP reads 0). */
	UPROPERTY(EditAnywhere, Category = Settings)
	float MissingCurveAlpha = 0.f;

	virtual void Initialize_AnyThread(const FAnimationInitializeContext& Context) override;
	virtual void CacheBones_AnyThread(const FAnimationCacheBonesContext& Context) override;
	virtual void Update_AnyThread(const FAnimationUpdateContext& Context) override;
	virtual void Evaluate_AnyThread(FPoseContext& Output) override;
	virtual void GatherDebugData(FNodeDebugData& DebugData) override;

private:
	/** This instance's anim nodes by address (the sample graph's copies included). */
	TMap<const void*, const UScriptStruct*> NodeTypes;
	const UObject* NodeTypesOwner = nullptr;
	FName LastClip;
	float LastAlpha = 0.f;

	/** The steering alpha, eased toward the anim instance's SteeringEnabled() over 0.1 s. */
	float SteerAlpha = 0.f;

	/** The turn-in-place steering node's alpha (GASP's second node), eased over 0.1 s. */
	float TurnSteerAlpha = 0.f;
};
