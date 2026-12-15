#include "AnimBuildALSMovement.h"

#include "AnimBuildALSCharacter.h"

namespace AnimBuildALSMovement
{
	// FLAG_Custom_0 / _1: the gait in two bits (0 walking, 1 running, 2 sprinting)
	constexpr uint8 GaitShift = 4;
	constexpr uint8 GaitMask = 0x30;
}

float UAnimBuildALSMovementComponent::GetMaxSpeed() const
{
	const AAnimBuildALSCharacter* ALS = Cast<AAnimBuildALSCharacter>(CharacterOwner);
	if (!ALS || (!IsMovingOnGround() && !IsFalling()))
	{
		return Super::GetMaxSpeed();
	}
	return ALS->GetMaxSpeedFor(static_cast<EAnimBuildGait>(FMath::Min<uint8>(AllowedGait, 2)), GetCurrentAcceleration());
}

float UAnimBuildALSMovementComponent::GetMaxAcceleration() const
{
	const AAnimBuildALSCharacter* ALS = Cast<AAnimBuildALSCharacter>(CharacterOwner);
	return ALS && IsMovingOnGround() ? ALS->GetMovementCurveValue().X : Super::GetMaxAcceleration();
}

float UAnimBuildALSMovementComponent::GetMaxBrakingDeceleration() const
{
	const AAnimBuildALSCharacter* ALS = Cast<AAnimBuildALSCharacter>(CharacterOwner);
	if (!ALS || !IsMovingOnGround())
	{
		return Super::GetMaxBrakingDeceleration();
	}
	return ALS->StopBrakingDeceleration > 0.f && GetCurrentAcceleration().IsNearlyZero() ? ALS->StopBrakingDeceleration : ALS->GetMovementCurveValue().Y;
}

void UAnimBuildALSMovementComponent::PhysWalking(float DeltaTime, int32 Iterations)
{
	// ALS: the ground friction from the movement curve, per move
	if (const AAnimBuildALSCharacter* ALS = Cast<AAnimBuildALSCharacter>(CharacterOwner))
	{
		GroundFriction = ALS->GetMovementCurveValue().Z;
	}
	Super::PhysWalking(DeltaTime, Iterations);
}

void UAnimBuildALSMovementComponent::UpdateFromCompressedFlags(uint8 Flags)
{
	Super::UpdateFromCompressedFlags(Flags);
	AllowedGait = (Flags & AnimBuildALSMovement::GaitMask) >> AnimBuildALSMovement::GaitShift;
}

FNetworkPredictionData_Client* UAnimBuildALSMovementComponent::GetPredictionData_Client() const
{
	if (!ClientPredictionData)
	{
		UAnimBuildALSMovementComponent* MutableThis = const_cast<UAnimBuildALSMovementComponent*>(this);
		MutableThis->ClientPredictionData = new FAnimBuildPredictionData(*this);
		// ALS's smoothing distances
		MutableThis->ClientPredictionData->MaxSmoothNetUpdateDist = 92.f;
		MutableThis->ClientPredictionData->NoSmoothNetUpdateDist = 140.f;
	}
	return ClientPredictionData;
}

void UAnimBuildALSMovementComponent::OnClientCorrectionReceived(FNetworkPredictionData_Client_Character& ClientData, float TimeStamp, FVector NewLocation,
                                                                FVector NewVelocity, FMovementBaseInterfaceData* NewMovementBaseInterfaceData, FName NewBaseBoneName,
                                                                bool bHasBase, bool bBaseRelativePosition, uint8 ServerMovementMode, FVector ServerGravityDirection)
{
	++ClientCorrections;
	Super::OnClientCorrectionReceived(ClientData, TimeStamp, NewLocation, NewVelocity, NewMovementBaseInterfaceData, NewBaseBoneName, bHasBase,
	                                  bBaseRelativePosition, ServerMovementMode, ServerGravityDirection);
}

void FAnimBuildSavedMove::Clear()
{
	Super::Clear();
	SavedGait = 1;
}

uint8 FAnimBuildSavedMove::GetCompressedFlags() const
{
	return Super::GetCompressedFlags() | ((SavedGait << AnimBuildALSMovement::GaitShift) & AnimBuildALSMovement::GaitMask);
}

bool FAnimBuildSavedMove::CanCombineWith(const FSavedMovePtr& NewMove, ACharacter* InCharacter, float MaxDelta) const
{
	return SavedGait == static_cast<FAnimBuildSavedMove*>(NewMove.Get())->SavedGait && Super::CanCombineWith(NewMove, InCharacter, MaxDelta);
}

void FAnimBuildSavedMove::SetMoveFor(ACharacter* C, float InDeltaTime, FVector const& NewAccel, FNetworkPredictionData_Client_Character& ClientData)
{
	Super::SetMoveFor(C, InDeltaTime, NewAccel, ClientData);
	if (const UAnimBuildALSMovementComponent* Movement = Cast<UAnimBuildALSMovementComponent>(C->GetCharacterMovement()))
	{
		SavedGait = Movement->AllowedGait;
	}
}

void FAnimBuildSavedMove::PrepMoveFor(ACharacter* C)
{
	Super::PrepMoveFor(C);
	// replaying a move after a correction: with the gait it was made with
	if (UAnimBuildALSMovementComponent* Movement = Cast<UAnimBuildALSMovementComponent>(C->GetCharacterMovement()))
	{
		Movement->AllowedGait = SavedGait;
	}
}

FSavedMovePtr FAnimBuildPredictionData::AllocateNewMove()
{
	return MakeShared<FAnimBuildSavedMove>();
}
