// ALS's camera (ALS-Community, MIT: AALSPlayerCameraManager::CustomCameraBehavior) for characters built by tools/anim-build,
// and the player controller that uses it. ALS drives the camera's parameters from the curves of a camera behavior
// AnimBP; here the character carries them as a small table, one row per state, filled by the builder (from ALS's own
// camera poses when the reference project has them, else ALS's values as defaults).
#pragma once

#include "CoreMinimal.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/PlayerController.h"
#include "AnimBuildALSCamera.generated.h"

class AAnimBuildALSCharacter;

/** One state's camera parameters (the curves ALS's camera behavior AnimBP outputs). */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildCameraParams
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	float RotationLagSpeed = 20.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	FVector PivotLagSpeed = FVector(10.f, 10.f, 15.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	FVector PivotOffset = FVector(0.f, 0.f, 0.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	FVector CameraOffset = FVector(-200.f, 0.f, 20.f);

	FAnimBuildCameraParams Lerp(const FAnimBuildCameraParams& B, float Alpha) const;
};

UCLASS()
class ANIMBUILDRUNTIME_API AAnimBuildALSCameraManager : public APlayerCameraManager
{
	GENERATED_BODY()

public:
	/** The parameters in use (blended toward the character's current state's row). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Camera")
	FAnimBuildCameraParams Current;

	/** 0 third person .. 1 first person (ALS Weight_FirstPerson). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Camera")
	float FirstPersonWeight = 0.f;

	/** Where the camera's own trace stopped it (ALS: the camera pushed in front of a wall), for tests. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Camera")
	bool bTraceBlocked = false;

protected:
	virtual void UpdateViewTargetInternal(FTViewTarget& OutVT, float DeltaTime) override;

private:
	bool CustomCameraBehavior(AAnimBuildALSCharacter* Character, float DeltaTime, FVector& Location, FRotator& Rotation, float& FOV);
	FTransform SmoothedPivotTarget = FTransform::Identity;
	bool bHasPivot = false;
};

/** The player controller a built character's game mode uses: it brings ALS's camera manager. */
UCLASS()
class ANIMBUILDRUNTIME_API AAnimBuildALSPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AAnimBuildALSPlayerController();
};
