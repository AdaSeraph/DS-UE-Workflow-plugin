#include "AnimBuildALSCamera.h"

#include "AnimBuildALSCharacter.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"

FAnimBuildCameraParams FAnimBuildCameraParams::Lerp(const FAnimBuildCameraParams& B, float Alpha) const
{
	FAnimBuildCameraParams Out;
	Out.RotationLagSpeed = FMath::Lerp(RotationLagSpeed, B.RotationLagSpeed, Alpha);
	Out.PivotLagSpeed = FMath::Lerp(PivotLagSpeed, B.PivotLagSpeed, Alpha);
	Out.PivotOffset = FMath::Lerp(PivotOffset, B.PivotOffset, Alpha);
	Out.CameraOffset = FMath::Lerp(CameraOffset, B.CameraOffset, Alpha);
	return Out;
}

AAnimBuildALSPlayerController::AAnimBuildALSPlayerController()
{
	PlayerCameraManagerClass = AAnimBuildALSCameraManager::StaticClass();
}

void AAnimBuildALSCameraManager::UpdateViewTargetInternal(FTViewTarget& OutVT, float DeltaTime)
{
	AAnimBuildALSCharacter* Character = Cast<AAnimBuildALSCharacter>(OutVT.Target);
	FVector Location;
	FRotator Rotation;
	float FOV = 90.f;
	if (Character && CustomCameraBehavior(Character, DeltaTime, Location, Rotation, FOV))
	{
		OutVT.POV.Location = Location;
		OutVT.POV.Rotation = Rotation;
		OutVT.POV.FOV = FOV;
		return;
	}
	Super::UpdateViewTargetInternal(OutVT, DeltaTime);
}

bool AAnimBuildALSCameraManager::CustomCameraBehavior(AAnimBuildALSCharacter* Character, float DeltaTime, FVector& Location, FRotator& Rotation, float& FOV)
{
	if (!GetOwningPlayerController() || !Character->GetMesh())
	{
		return false;
	}
	// the state's parameters, eased toward (ALS blends its camera behavior states over about 0.5 s)
	const FAnimBuildCameraParams Target = Character->GetCameraParams();
	Current = Current.Lerp(Target, FMath::Clamp(DeltaTime * 4.f, 0.f, 1.f));
	FirstPersonWeight = FMath::FInterpTo(FirstPersonWeight, Character->bFirstPerson ? 1.f : 0.f, DeltaTime, 10.f);
	const FTransform PivotTarget = Character->GetThirdPersonPivotTarget();
	if (!bHasPivot)
	{
		SmoothedPivotTarget = PivotTarget;
		bHasPivot = true;
	}
	// ALS: rotation lags the control rotation
	const FRotator TargetCameraRotation = FMath::RInterpTo(GetCameraRotation(), GetOwningPlayerController()->GetControlRotation(), DeltaTime,
	                                                       Current.RotationLagSpeed);
	// ALS CalculateAxisIndependentLag: the pivot follows the character per axis of the camera's yaw frame
	FRotator Yaw = TargetCameraRotation;
	Yaw.Pitch = Yaw.Roll = 0.f;
	const FVector Cur = Yaw.UnrotateVector(SmoothedPivotTarget.GetLocation());
	const FVector Tgt = Yaw.UnrotateVector(PivotTarget.GetLocation());
	const FVector Lagged(FMath::FInterpTo(Cur.X, Tgt.X, DeltaTime, Current.PivotLagSpeed.X), FMath::FInterpTo(Cur.Y, Tgt.Y, DeltaTime, Current.PivotLagSpeed.Y),
	                     FMath::FInterpTo(Cur.Z, Tgt.Z, DeltaTime, Current.PivotLagSpeed.Z));
	SmoothedPivotTarget = FTransform(PivotTarget.GetRotation(), Yaw.RotateVector(Lagged));
	const FRotator PivotRot = SmoothedPivotTarget.Rotator();
	const FVector PivotLocation = SmoothedPivotTarget.GetLocation() + FRotationMatrix(PivotRot).GetUnitAxis(EAxis::X) * Current.PivotOffset.X
		+ FRotationMatrix(PivotRot).GetUnitAxis(EAxis::Y) * Current.PivotOffset.Y + FRotationMatrix(PivotRot).GetUnitAxis(EAxis::Z) * Current.PivotOffset.Z;
	const FRotationMatrix CamAxes(TargetCameraRotation);
	// the shoulder: ALS's curves put the camera to the right; the left shoulder mirrors the side offset
	const float Side = Character->bRightShoulder ? 1.f : -1.f;
	FVector TargetCameraLocation = PivotLocation + CamAxes.GetUnitAxis(EAxis::X) * Current.CameraOffset.X
		+ CamAxes.GetUnitAxis(EAxis::Y) * Current.CameraOffset.Y * Side + CamAxes.GetUnitAxis(EAxis::Z) * Current.CameraOffset.Z;
	// ALS: a sphere trace from the shoulder to the camera keeps it in front of walls (radius 15)
	FCollisionQueryParams Params(SCENE_QUERY_STAT(AnimBuildALSCamera), false, Character);
	Params.AddIgnoredActor(this);
	FHitResult Hit;
	const FVector TraceOrigin = Character->GetCameraTraceOrigin();
	bTraceBlocked = GetWorld()->SweepSingleByChannel(Hit, TraceOrigin, TargetCameraLocation, FQuat::Identity, ECC_Camera, FCollisionShape::MakeSphere(15.f), Params)
		&& Hit.IsValidBlockingHit();
	if (bTraceBlocked)
	{
		TargetCameraLocation += Hit.Location - Hit.TraceEnd;
	}
	// first person: the head's camera point (ALS FP_Camera)
	Location = FMath::Lerp(TargetCameraLocation, Character->GetFirstPersonCameraTarget(), FirstPersonWeight);
	Rotation = TargetCameraRotation;
	FOV = FMath::Lerp(Character->ThirdPersonFOV, Character->FirstPersonFOV, FirstPersonWeight);
	return true;
}
