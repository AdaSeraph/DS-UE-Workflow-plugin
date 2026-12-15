#pragma once

#include "CoreMinimal.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "AnimBuildALSMovement.generated.h"

enum class EAnimBuildGait : uint8;

/**
 * ALS's UALSCharacterMovementComponent: the movement settings belong to the movement simulation, so a client's gait
 * change is predicted. The allowed gait travels with every saved move (two custom compressed flags; ALS sends a
 * "settings changed" flag plus an RPC), the server simulates each move with the gait the client used, and the walk
 * speed, acceleration, braking and friction are computed inside the move from the character's movement model
 * (AAnimBuildALSCharacter::GetGaitSpeed / MovementCurve) instead of being set from the character's tick. Without this
 * a client that sprints moves faster than the server lets it until the RPC lands, and is corrected.
 */
UCLASS()
class ANIMBUILDRUNTIME_API UAnimBuildALSMovementComponent : public UCharacterMovementComponent
{
	GENERATED_BODY()

public:
	/** The gait this move is simulated with: set by the controlling machine each tick, read from the flags on the server. */
	uint8 AllowedGait = 1;

	/** Corrections this client has received from the server (a measure of how well its moves are predicted). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Movement")
	int32 ClientCorrections = 0;

	virtual float GetMaxSpeed() const override;
	virtual float GetMaxAcceleration() const override;
	virtual float GetMaxBrakingDeceleration() const override;
	virtual void PhysWalking(float DeltaTime, int32 Iterations) override;
	virtual void UpdateFromCompressedFlags(uint8 Flags) override;
	virtual class FNetworkPredictionData_Client* GetPredictionData_Client() const override;

protected:
	virtual void OnClientCorrectionReceived(class FNetworkPredictionData_Client_Character& ClientData, float TimeStamp, FVector NewLocation,
	                                        FVector NewVelocity, FMovementBaseInterfaceData* NewMovementBaseInterfaceData, FName NewBaseBoneName,
	                                        bool bHasBase, bool bBaseRelativePosition, uint8 ServerMovementMode, FVector ServerGravityDirection) override;
};

/** A saved move that carries the allowed gait. */
class FAnimBuildSavedMove : public FSavedMove_Character
{
public:
	typedef FSavedMove_Character Super;
	uint8 SavedGait = 1;

	virtual void Clear() override;
	virtual uint8 GetCompressedFlags() const override;
	virtual bool CanCombineWith(const FSavedMovePtr& NewMove, ACharacter* InCharacter, float MaxDelta) const override;
	virtual void SetMoveFor(ACharacter* C, float InDeltaTime, FVector const& NewAccel, class FNetworkPredictionData_Client_Character& ClientData) override;
	virtual void PrepMoveFor(ACharacter* C) override;
};

class FAnimBuildPredictionData : public FNetworkPredictionData_Client_Character
{
public:
	typedef FNetworkPredictionData_Client_Character Super;
	explicit FAnimBuildPredictionData(const UCharacterMovementComponent& ClientMovement) : Super(ClientMovement) {}
	virtual FSavedMovePtr AllocateNewMove() override;
};
