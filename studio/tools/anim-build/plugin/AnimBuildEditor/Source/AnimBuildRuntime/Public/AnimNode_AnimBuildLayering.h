// ALS's per-part overlay layering (ALS V4 / ALS-Refactored / GASPALS' ABP_LayerBlending) as one anim node, with
// the parts given as data so any rig's chains can be parts. Inputs: the locomotion pose, the overlay pose (the pose
// a prop or a state holds) and a base pose (the neutral pose the locomotion delta is measured from).
//
// Per part P, with W = curve Layering_P, A = Layering_P_Add, S = Layering_P_LS (read from the overlay pose's curves,
// the part's defaults where a curve is absent):
//   OverlayAdd = Overlay + A * (Locomotion - BasePose)          (mesh-space rotation delta; local delta for S)
//   P          = lerp(Locomotion, OverlayAdd, W)                (rotations blended in mesh space)
//   arms:        lerp(mesh-space result, local-space result, S) (S = 1: the arm follows the torso)
// W = 0: the part keeps the locomotion. W = 1, A = 0: the overlay overrides it. W = 1, A = 1: the overlay plus the
// locomotion's motion (arm swing, lean). Then fingers from the overlay (Layering_Hand_*), a procedural aim spread
// over the spine, and hand IK: the off hand goes back to where the overlay pose holds it relative to the main hand
// (two-handed props), weight Enable_HandIK_*.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimNodeBase.h"
#include "BoneContainer.h"
#include "AnimNode_AnimBuildLayering.generated.h"

class UAnimSequenceBase;
class UBlendSpace;

/** One body part: these bones and everything below them, down to the next part's roots. */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildLayerPart
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = Part)
	FName Name;

	UPROPERTY(EditAnywhere, Category = Part)
	TArray<FBoneReference> Roots;

	/** Overlay weight curve (ALS: Layering_<Part>). */
	UPROPERTY(EditAnywhere, Category = Part)
	FName WeightCurve;

	/** How much of the locomotion delta rides on the overlay (ALS: Layering_<Part>_Add). */
	UPROPERTY(EditAnywhere, Category = Part)
	FName AdditiveCurve;

	/** Arms: local-space share (ALS: Layering_Arm_<Side>_LS). None: mesh space only. */
	UPROPERTY(EditAnywhere, Category = Part)
	FName LocalSpaceCurve;

	UPROPERTY(EditAnywhere, Category = Part)
	float DefaultWeight = 0.f;

	UPROPERTY(EditAnywhere, Category = Part)
	float DefaultAdditive = 0.f;

	UPROPERTY(EditAnywhere, Category = Part)
	float DefaultLocalSpace = 0.f;
};

/** Fingers: the bones below Hand take the overlay's local rotations (ALS: Layering_Hand_<Side>). */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildLayerHand
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = Hand)
	FBoneReference Hand;

	UPROPERTY(EditAnywhere, Category = Hand)
	FName WeightCurve;

	UPROPERTY(EditAnywhere, Category = Hand)
	float DefaultWeight = 0.f;
};

/** Hand IK: Hand (end of UpperArm -> LowerArm -> Hand) goes to its overlay-pose transform relative to MainHand. */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildHandIK
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = HandIK)
	FBoneReference UpperArm;

	UPROPERTY(EditAnywhere, Category = HandIK)
	FBoneReference LowerArm;

	UPROPERTY(EditAnywhere, Category = HandIK)
	FBoneReference Hand;

	UPROPERTY(EditAnywhere, Category = HandIK)
	FBoneReference MainHand;

	/** ALS: Enable_HandIK_<Side>. */
	UPROPERTY(EditAnywhere, Category = HandIK)
	FName WeightCurve;

	UPROPERTY(EditAnywhere, Category = HandIK)
	float DefaultWeight = 0.f;
};

/** One base pose: a frame of a neutral pose animation. */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildBasePose
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = Base)
	TObjectPtr<UAnimSequenceBase> Sequence;

	UPROPERTY(EditAnywhere, Category = Base)
	float Time = 0.f;
};

USTRUCT(BlueprintInternalUseOnly)
struct ANIMBUILDRUNTIME_API FAnimNode_AnimBuildLayering : public FAnimNode_Base
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = Links)
	FPoseLink Locomotion;

	UPROPERTY(EditAnywhere, Category = Links)
	FPoseLink Overlay;

	UPROPERTY(EditAnywhere, Category = Links)
	FPoseLink BasePose;

	/**
	 * Overlay as an asset (GASPALS' PDA_OverlayPose role), used when the Overlay link is not connected. Changing it at
	 * runtime (UAnimBuildMotionMatchingAnimInstance::OverlayPose) crossfades from the previous one over OverlayBlendTime.
	 */
	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	TObjectPtr<UAnimSequenceBase> OverlaySequence;

	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	float OverlayTime = 0.f;

	UPROPERTY(EditAnywhere, Category = Overlay)
	float OverlayBlendTime = 0.25f;

	/** Base pose as an asset, used when the BasePose link is not connected and BasePoses is empty. */
	UPROPERTY(EditAnywhere, Category = Overlay)
	TObjectPtr<UAnimSequenceBase> BaseSequence;

	UPROPERTY(EditAnywhere, Category = Overlay)
	float BaseTime = 0.f;

	/**
	 * Base poses by state (GASPALS' SM_BasePoses: Pose_Neutral_{Stand,Crouch}_{Idle,Move}), in the order stand idle,
	 * stand move, crouch idle, crouch move. Used when the BasePose link is not connected; a missing crouch entry
	 * falls back to the standing one, a missing idle / move entry to the other.
	 */
	UPROPERTY(EditAnywhere, Category = Overlay)
	TArray<FAnimBuildBasePose> BasePoses;

	/**
	 * The overlay's idle variant (GASPALS' Pose_<Overlay>_Stand_<Mode>_Idle; OverlaySequence is the _Move one): shown
	 * while not moving, blended with the same weight as the base poses, as GASPALS' overlay layers do. None: the
	 * overlay has one pose for every state.
	 */
	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	TObjectPtr<UAnimSequenceBase> OverlayIdleSequence;

	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	float OverlayIdleTime = 0.f;

	/** The overlay's crouched poses (GASPALS' Pose_<Overlay>_Crouch_<Mode>), moving and standing still, blended in by
	 *  the stance weight. None: crouched shows the standing ones. */
	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	TObjectPtr<UAnimSequenceBase> OverlayCrouchSequence;

	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	TObjectPtr<UAnimSequenceBase> OverlayCrouchIdleSequence;

	/** State: bit 0 moving, bit 1 crouched (UAnimBuildMotionMatchingAnimInstance::BaseState). */
	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	int32 BaseIndex = 0;

	/**
	 * Aim sweep (GASPALS' Aiming state: Apply Mesh Space Additive of AO_<Overlay>_<Stance>_Sweep at time
	 * MapRangeClamped(aim pitch, -90, 90, 1, 0), alpha the state's weight), added to the overlay pose before the
	 * layering, standing and crouched blended by the stance weight. None: no sweep.
	 */
	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	TObjectPtr<UAnimSequenceBase> AimSweep;

	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	TObjectPtr<UAnimSequenceBase> AimSweepCrouch;

	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	float AimSweepAlpha = 0.f;

	/**
	 * Overlay base style (GASPALS' OverlayBase layer, ABP_OverlayBase_<Style>): a style's poses (stand idle, stand move,
	 * crouch idle, crouch move) against the neutral ones (StyleNeutralPoses: stand, crouch; GASPALS' Pose_Base_Stand /
	 * Pose_Base_Crouch) make a mesh-space additive ("Pose Additive" in ABP_LayerBlending), added on every part after the
	 * locomotion delta, scaled by the part's additive curve (legs / pelvis in full). Empty: no style.
	 */
	UPROPERTY(EditAnywhere, Category = Overlay, meta = (PinHiddenByDefault))
	TArray<FAnimBuildBasePose> StylePoses;

	UPROPERTY(EditAnywhere, Category = Overlay)
	TArray<FAnimBuildBasePose> StyleNeutralPoses;

	/** Crossfade when StylePoses changes (GASPALS inertializes its linked OverlayBase layer). */
	UPROPERTY(EditAnywhere, Category = Overlay)
	float StyleBlendTime = 0.25f;

	/** Linear blend time between idle and moving, base and overlay (GASPALS: Blend Poses (E_MovementState) 0.1 s). */
	UPROPERTY(EditAnywhere, Category = Overlay)
	float MoveBlendTime = 0.1f;

	/** Linear blend time between standing and crouched (GASPALS: Blend Poses (E_Stance) 1.0 s). */
	UPROPERTY(EditAnywhere, Category = Overlay)
	float StanceBlendTime = 1.f;

	/** Scales every part's weight (0: locomotion only), e.g. to fade an overlay in or out. */
	UPROPERTY(EditAnywhere, Category = Settings, meta = (PinShownByDefault))
	float Alpha = 1.f;

	UPROPERTY(EditAnywhere, Category = Settings)
	TArray<FAnimBuildLayerPart> Parts;

	UPROPERTY(EditAnywhere, Category = Settings)
	TArray<FAnimBuildLayerHand> Hands;

	UPROPERTY(EditAnywhere, Category = Settings)
	TArray<FAnimBuildHandIK> HandIK;

	/** Scales every hand IK weight: GASPALS runs its hand IK only with no montage on the default slot and on the
	 *  ground (UAnimBuildMotionMatchingAnimInstance::HandIKAlpha). */
	UPROPERTY(EditAnywhere, Category = Settings, meta = (PinHiddenByDefault))
	float HandIKAlpha = 1.f;

	/**
	 * Movement lean (GASPALS: Apply Mesh Space Additive of BS1D_Additive_Lean_Run at LeanLR = Get_LeanAmount.X, alpha
	 * IsMoving over 0.2 s), applied after the layering, before the aim. None: no lean.
	 */
	UPROPERTY(EditAnywhere, Category = Lean)
	TObjectPtr<UBlendSpace> LeanBlendSpace;

	UPROPERTY(EditAnywhere, Category = Lean, meta = (PinHiddenByDefault))
	float LeanAmount = 0.f;

	UPROPERTY(EditAnywhere, Category = Lean, meta = (PinHiddenByDefault))
	float LeanAlpha = 0.f;

	/** Aim (degrees, relative to the actor), spread evenly over AimBones in component space after the layering. */
	UPROPERTY(EditAnywhere, Category = Aim, meta = (PinHiddenByDefault))
	float AimYaw = 0.f;

	UPROPERTY(EditAnywhere, Category = Aim, meta = (PinHiddenByDefault))
	float AimPitch = 0.f;

	UPROPERTY(EditAnywhere, Category = Aim)
	TArray<FBoneReference> AimBones;

	/** The rig's forward and up axes in component space (pitch turns about forward x up). */
	UPROPERTY(EditAnywhere, Category = Aim)
	FVector ForwardAxis = FVector(0.f, 1.f, 0.f);

	UPROPERTY(EditAnywhere, Category = Aim)
	FVector UpAxis = FVector(0.f, 0.f, 1.f);

	/** ALS: Enable_SpineRotation. */
	UPROPERTY(EditAnywhere, Category = Aim)
	FName AimCurve;

	UPROPERTY(EditAnywhere, Category = Aim)
	float DefaultAimWeight = 1.f;

	/** Last evaluated weight per part / hand / hand IK, for debugging and tests. */
	TArray<float> LastWeights;

	/** How far the state blends are toward moving and toward crouched (0..1), for debugging and tests. */
	float MoveAlpha = 0.f;
	float CrouchAlpha = 0.f;

	virtual void Initialize_AnyThread(const FAnimationInitializeContext& Context) override;
	virtual void CacheBones_AnyThread(const FAnimationCacheBonesContext& Context) override;
	virtual void Update_AnyThread(const FAnimationUpdateContext& Context) override;
	virtual void Evaluate_AnyThread(FPoseContext& Output) override;
	virtual void GatherDebugData(FNodeDebugData& DebugData) override;

private:
	void EvaluateOverlay(FPoseContext& Out);
	void EvaluateBase(FPoseContext& Out);

	/** One overlay (its move and idle variants) blended by MoveAlpha. */
	void EvaluateOverlayPair(FPoseContext& Out, UAnimSequenceBase* Move, float MoveTime, UAnimSequenceBase* Idle, float IdleTime) const;

	/** One overlay set: the standing pair, and the crouched pair blended in by CrouchAlpha. */
	void EvaluateOverlaySet(FPoseContext& Out, int32 Which) const;

	/** BasePoses entry for crouched / moving, with the fallbacks; INDEX_NONE when there is none. */
	int32 ResolveBaseIndex(bool bCrouched, bool bMoving) const;

	/** Poses (stand idle, stand move, crouch idle, crouch move; or stand, crouch) blended by MoveAlpha / CrouchAlpha. */
	bool EvaluateStatePoses(const TArray<FAnimBuildBasePose>& Poses, FPoseContext& Out) const;

	/** The style additive (style - neutral, mesh-space rotation) for Poses, into Out; false: none. */
	bool EvaluateStyleAdditive(const TArray<FAnimBuildBasePose>& Poses, FPoseContext& Out) const;

	TArray<FAnimBuildBasePose> ShownStyle;
	TArray<FAnimBuildBasePose> PreviousStyle;
	float StyleSwitchAlpha = 1.f;

	bool bStateBlendStarted = false;

	/** The overlay being shown, the one it replaced and how far the crossfade is (1: done). */
	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> ShownOverlay;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> PreviousOverlay;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> ShownIdle;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> PreviousIdle;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> ShownCrouch;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> ShownCrouchIdle;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> PreviousCrouch;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> PreviousCrouchIdle;

	float ShownTime = 0.f;
	float PreviousTime = 0.f;
	float ShownIdleTime = 0.f;
	float PreviousIdleTime = 0.f;
	float SwitchAlpha = 1.f;

	/** Per compact bone: index into Parts (-1: none) and into Hands for fingers (-1: none). */
	TArray<int16> BonePart;
	TArray<int16> BoneHand;
};
