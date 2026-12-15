// The rest of ALS-Community's character kit (MIT) for characters built by tools/anim-build: its AI controller (wander to
// random reachable points: ALSAIController + BTTask_GetRandomLocation, without a behavior tree asset), its footstep and
// camera-shake notifies (ALSAnimNotifyFootstep, ALSAnimNotifyCameraShake) and its debug component (on-screen state and
// traces: ALSDebugComponent).
#pragma once

#include "CoreMinimal.h"
#include "AIController.h"
#include "Animation/AnimNotifies/AnimNotify.h"
#include "Components/ActorComponent.h"
#include "Chaos/ChaosEngineInterface.h"
#include "AnimBuildALSExtras.generated.h"

class USoundBase;
class UMaterialInterface;
class UCameraShakeBase;

/** ALS's AI: walks to a random reachable point within WanderRadius, waits, picks the next one. */
UCLASS()
class ANIMBUILDRUNTIME_API AAnimBuildALSAIController : public AAIController
{
	GENERATED_BODY()

public:
	AAnimBuildALSAIController();
	virtual void Tick(float DeltaSeconds) override;
	virtual void OnPossess(APawn* InPawn) override;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS AI")
	float WanderRadius = 1000.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS AI")
	float WaitTime = 1.f;

	/** ALS BTTask_SetFocusToPlayer: look at the player while wandering (in looking-direction mode). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS AI")
	bool bFocusOnPlayer = false;

	/** Points reached so far (for tests). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS AI")
	int32 PointsReached = 0;

private:
	FVector Destination = FVector::ZeroVector;
	bool bMoving = false;
	bool bDirect = false;
	float Waited = 0.f;
	bool PickDestination();
};

/** One surface's footstep effect (ALS FALSHitFX, reduced to sound and decal). */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildFootstepFX
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	TEnumAsByte<EPhysicalSurface> Surface = SurfaceType_Default;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	TObjectPtr<USoundBase> Sound;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	TObjectPtr<UMaterialInterface> Decal;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	FVector DecalSize = FVector(10.f, 20.f, 10.f);

	/** ALS FootstepDataTable: the decal's rotation on top of the foot's (the print turns with the foot), its offset
	 *  in the character's frame, and how long it stays. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	FRotator DecalRotationOffset = FRotator(-90.f, 0.f, 0.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	FVector DecalLocationOffset = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	float DecalLifeSpan = 4.f;
};

/**
 * ALS AnimNotifyFootstep: a trace down from the foot; the surface picks the effect (the character's FootstepFX table,
 * the default surface's row as fallback); the sound's volume is scaled down by the Mask_FootstepSound curve.
 */
UCLASS(meta = (DisplayName = "AnimBuild Footstep"))
class ANIMBUILDRUNTIME_API UAnimBuildFootstepNotify : public UAnimNotify
{
	GENERATED_BODY()

public:
	virtual void Notify(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, const FAnimNotifyEventReference& EventReference) override;
	virtual FString GetNotifyName_Implementation() const override { return FString::Printf(TEXT("Footstep %s"), *FootBone.ToString()); }

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	FName FootBone = TEXT("foot_l");

	/** ALS AnimNotifyFootstep bMirrorDecalX / Y / Z: one foot's print is the other's mirrored (ALS's left-foot notifies). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	bool bMirrorDecalX = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	bool bMirrorDecalY = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	bool bMirrorDecalZ = false;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	float TraceLength = 50.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Footstep")
	float VolumeMultiplier = 1.f;
};

/** ALS AnimNotifyCameraShake: plays a camera shake on the owning player's camera. */
UCLASS(meta = (DisplayName = "AnimBuild Camera Shake"))
class ANIMBUILDRUNTIME_API UAnimBuildCameraShakeNotify : public UAnimNotify
{
	GENERATED_BODY()

public:
	virtual void Notify(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, const FAnimNotifyEventReference& EventReference) override;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera Shake")
	TSubclassOf<UCameraShakeBase> ShakeClass;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera Shake")
	float Scale = 1.f;
};

/**
 * ALS DebugComponent: key 1 shows the character's state on screen (rotation mode, gait, stance, overlay, action, speed,
 * the anim graph's state), key 2 draws its traces (mantle, foot IK, land prediction, camera).
 */
UCLASS(ClassGroup = (AnimBuild), meta = (BlueprintSpawnableComponent))
class ANIMBUILDRUNTIME_API UAnimBuildALSDebugComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UAnimBuildALSDebugComponent();
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Debug")
	bool bShowHud = false;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Debug")
	bool bShowTraces = false;

	/** The text last put on screen (for tests). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Debug")
	FString LastHudText;

	UFUNCTION(BlueprintCallable, Category = "ALS Debug")
	void ToggleHud() { bShowHud = !bShowHud; }

	UFUNCTION(BlueprintCallable, Category = "ALS Debug")
	void ToggleTraces() { bShowTraces = !bShowTraces; }

	/** Draws a line for a trace the character makes, when traces are shown. */
	void Trace(const FVector& Start, const FVector& End, bool bHit, const FVector& HitPoint) const;
};
