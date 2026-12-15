#include "AnimBuildALSExtras.h"

#include "AnimBuildALSAnimInstance.h"
#include "AnimBuildALSCharacter.h"
#include "Camera/CameraShakeBase.h"
#include "Components/DecalComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "NavigationSystem.h"
#include "Navigation/PathFollowingComponent.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "Sound/SoundBase.h"

// ---------------------------------------------------------------------------------------------------- AI controller

AAnimBuildALSAIController::AAnimBuildALSAIController()
{
	PrimaryActorTick.bCanEverTick = true;
}

void AAnimBuildALSAIController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);
	bMoving = false;
	Waited = WaitTime;
}

bool AAnimBuildALSAIController::PickDestination()
{
	// ALS BTTask_GetRandomLocation: a random reachable point within the radius; without navigation data a random point
	// on a circle (straight-line moves)
	APawn* MyPawn = GetPawn();
	if (!MyPawn)
	{
		return false;
	}
	const FVector Origin = MyPawn->GetActorLocation();
	if (UNavigationSystemV1* Nav = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld()))
	{
		FNavLocation Found;
		if (Nav->GetRandomReachablePointInRadius(Origin, WanderRadius, Found))
		{
			Destination = Found.Location;
			return true;
		}
	}
	const float Angle = FMath::FRandRange(0.f, 2.f * PI);
	Destination = Origin + FVector(FMath::Cos(Angle), FMath::Sin(Angle), 0.f) * FMath::FRandRange(0.5f, 1.f) * WanderRadius;
	return true;
}

void AAnimBuildALSAIController::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	APawn* MyPawn = GetPawn();
	if (!MyPawn)
	{
		return;
	}
	if (bFocusOnPlayer)
	{
		if (APawn* Player = UGameplayStatics::GetPlayerPawn(this, 0))
		{
			SetFocus(Player);
		}
	}
	if (bMoving)
	{
		const bool bArrived = FVector::Dist2D(MyPawn->GetActorLocation(), Destination) < 80.f;
		if (bDirect && !bArrived)
		{
			// no navigation data: walk straight at the point (ALS's AI moves with MoveTo on a navmesh)
			Waited += DeltaSeconds;
			MyPawn->AddMovementInput((Destination - MyPawn->GetActorLocation()).GetSafeNormal2D(), 1.f);
			if (Waited < 8.f)
			{
				return;
			}
		}
		if (bArrived || (bDirect ? Waited >= 8.f : GetMoveStatus() == EPathFollowingStatus::Idle))
		{
			bMoving = false;
			Waited = 0.f;
			PointsReached += bArrived ? 1 : 0;
		}
		return;
	}
	Waited += DeltaSeconds;
	if (Waited >= WaitTime && PickDestination())
	{
		// a navigation system without navmesh data (a level with no NavMeshBoundsVolume) fails every pathfinding move
		UNavigationSystemV1* Nav = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
		const bool bNav = Nav && Nav->GetDefaultNavDataInstance(FNavigationSystem::DontCreate) != nullptr;
		bDirect = !bNav || MoveToLocation(Destination, 50.f, true, true, false, true) == EPathFollowingRequestResult::Failed;
		bMoving = true;
		Waited = 0.f;
	}
}

// ---------------------------------------------------------------------------------------------------- notifies

void UAnimBuildFootstepNotify::Notify(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, const FAnimNotifyEventReference& EventReference)
{
	Super::Notify(MeshComp, Animation, EventReference);
	AAnimBuildALSCharacter* Character = MeshComp ? Cast<AAnimBuildALSCharacter>(MeshComp->GetOwner()) : nullptr;
	UWorld* World = MeshComp ? MeshComp->GetWorld() : nullptr;
	if (!Character || !World || !World->IsGameWorld())
	{
		return;
	}
	const FVector Foot = MeshComp->GetSocketLocation(FootBone);
	const FVector End = Foot - Character->GetActorUpVector() * TraceLength;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(AnimBuildFootstep), true, Character);
	Params.bReturnPhysicalMaterial = true;
	FHitResult Hit;
	if (!World->LineTraceSingleByChannel(Hit, Foot, End, ECC_Visibility, Params))
	{
		return;
	}
	const EPhysicalSurface Surface = Hit.PhysMaterial.IsValid() ? Hit.PhysMaterial->SurfaceType.GetValue() : SurfaceType_Default;
	const FAnimBuildFootstepFX* FX = Character->FootstepFX.FindByPredicate([Surface](const FAnimBuildFootstepFX& F) { return F.Surface == Surface; });
	if (!FX)
	{
		FX = Character->FootstepFX.FindByPredicate([](const FAnimBuildFootstepFX& F) { return F.Surface == SurfaceType_Default; });
	}
	Character->FootstepCount += 1;
	Character->LastFootstepBone = FootBone;
	if (!FX)
	{
		return;
	}
	const UAnimInstance* Anim = MeshComp->GetAnimInstance();
	const float Mask = Anim ? Anim->GetCurveValue(TEXT("Mask_FootstepSound")) : 0.f;
	if (FX->Sound)
	{
		UGameplayStatics::SpawnSoundAtLocation(World, FX->Sound, Hit.Location, FRotator::ZeroRotator, VolumeMultiplier * (1.f - Mask));
	}
	if (FX->Decal)
	{
		// ALS: at the foot's rotation plus the table's offset (a fixed rotation left every print facing one way), the
		// offset in the character's frame, the size mirrored for the other foot
		const FRotator FootRotation = MeshComp->GetSocketRotation(FootBone);
		const FVector Location = Hit.Location + Character->GetActorTransform().TransformVector(FX->DecalLocationOffset);
		const FVector Size(bMirrorDecalX ? -FX->DecalSize.X : FX->DecalSize.X, bMirrorDecalY ? -FX->DecalSize.Y : FX->DecalSize.Y,
		                   bMirrorDecalZ ? -FX->DecalSize.Z : FX->DecalSize.Z);
		UGameplayStatics::SpawnDecalAtLocation(World, FX->Decal, Size, Location, FootRotation + FX->DecalRotationOffset, FX->DecalLifeSpan);
	}
}

void UAnimBuildCameraShakeNotify::Notify(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, const FAnimNotifyEventReference& EventReference)
{
	Super::Notify(MeshComp, Animation, EventReference);
	const APawn* Pawn = MeshComp ? Cast<APawn>(MeshComp->GetOwner()) : nullptr;
	APlayerController* PC = Pawn ? Cast<APlayerController>(Pawn->GetController()) : nullptr;
	if (PC && PC->PlayerCameraManager && ShakeClass)
	{
		PC->PlayerCameraManager->StartCameraShake(ShakeClass, Scale);
	}
}

// ---------------------------------------------------------------------------------------------------- debug

UAnimBuildALSDebugComponent::UAnimBuildALSDebugComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
}

void UAnimBuildALSDebugComponent::Trace(const FVector& Start, const FVector& End, bool bHit, const FVector& HitPoint) const
{
	if (!bShowTraces || !GetWorld())
	{
		return;
	}
	DrawDebugLine(GetWorld(), Start, bHit ? HitPoint : End, FColor::Red, false, -1.f, 0, 1.5f);
	if (bHit)
	{
		DrawDebugLine(GetWorld(), HitPoint, End, FColor::Green, false, -1.f, 0, 1.5f);
		DrawDebugPoint(GetWorld(), HitPoint, 8.f, FColor::Yellow, false, -1.f);
	}
}

void UAnimBuildALSDebugComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	const AAnimBuildALSCharacter* Character = Cast<AAnimBuildALSCharacter>(GetOwner());
	if (!Character)
	{
		return;
	}
	const UAnimBuildALSAnimInstance* Anim = Character->GetMesh() ? Cast<UAnimBuildALSAnimInstance>(Character->GetMesh()->GetAnimInstance()) : nullptr;
	if (bShowHud)
	{
		const UEnum* Modes = StaticEnum<EAnimBuildRotationMode>();
		const UEnum* Gaits = StaticEnum<EAnimBuildGait>();
		const UEnum* Actions = StaticEnum<EAnimBuildAction>();
		const FString Overlay = Anim && Anim->OverlayNames.IsValidIndex(Anim->OverlayIndex) ? Anim->OverlayNames[Anim->OverlayIndex].ToString() : TEXT("-");
		LastHudText = FString::Printf(TEXT("Mode %s | Gait %s (desired %s) | %s | Overlay %s | Action %s | Speed %.0f | Graph %s | %s shoulder%s"),
		                              *Modes->GetNameStringByValue(static_cast<int64>(Character->RotationMode)),
		                              *Gaits->GetNameStringByValue(static_cast<int64>(Character->Gait)),
		                              *Gaits->GetNameStringByValue(static_cast<int64>(Character->DesiredGait)),
		                              Character->bIsCrouched ? TEXT("Crouching") : TEXT("Standing"), *Overlay,
		                              *Actions->GetNameStringByValue(static_cast<int64>(Character->Action)), Character->GetVelocity().Size2D(),
		                              Anim ? *Anim->DebugState : TEXT("-"), Character->bRightShoulder ? TEXT("right") : TEXT("left"),
		                              Character->bFirstPerson ? TEXT(" | first person") : TEXT(""));
		if (GEngine)
		{
			GEngine->AddOnScreenDebugMessage(static_cast<uint64>(reinterpret_cast<UPTRINT>(this)), 0.f, FColor::Cyan, LastHudText);
		}
	}
	if (bShowTraces && Anim)
	{
		// the feet's IK targets and locks (ALS's foot IK traces)
		for (const FName Bone : {Anim->IKFootBoneL, Anim->IKFootBoneR})
		{
			if (!Bone.IsNone())
			{
				const FVector P = Character->GetMesh()->GetSocketLocation(Bone);
				DrawDebugLine(GetWorld(), P + FVector(0, 0, 50.f), P - FVector(0, 0, 75.f), FColor::Blue, false, -1.f, 0, 1.f);
			}
		}
	}
}
