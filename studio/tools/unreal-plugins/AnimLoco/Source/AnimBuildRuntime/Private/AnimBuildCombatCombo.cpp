#include "AnimBuildCombatCombo.h"

#include "Animation/AnimInstance.h"
#include "Animation/AnimMontage.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/Actor.h"

namespace
{
UAnimBuildCombatComboComponent* FindComboComponent(const USkeletalMeshComponent* MeshComp)
{
	return MeshComp && MeshComp->GetOwner()
		? MeshComp->GetOwner()->FindComponentByClass<UAnimBuildCombatComboComponent>()
		: nullptr;
}
}

UAnimBuildCombatComboComponent::UAnimBuildCombatComboComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PrePhysics;
}

void UAnimBuildCombatComboComponent::BeginPlay()
{
	Super::BeginPlay();
	if (AActor* Owner = GetOwner())
	{
		PrimaryComponentTick.AddPrerequisite(Owner, Owner->PrimaryActorTick);
	}
}

const FAnimBuildComboSpec* UAnimBuildCombatComboComponent::FindCombo(FName ComboId) const
{
	return ComboData ? ComboData->Combos.FindByPredicate([ComboId](const FAnimBuildComboSpec& Spec)
	{
		return Spec.ComboId == ComboId;
	}) : nullptr;
}

UAnimInstance* UAnimBuildCombatComboComponent::GetAnimInstance() const
{
	const AActor* Owner = GetOwner();
	const USkeletalMeshComponent* Mesh = Owner ? Owner->FindComponentByClass<USkeletalMeshComponent>() : nullptr;
	return Mesh ? Mesh->GetAnimInstance() : nullptr;
}

FName UAnimBuildCombatComboComponent::ResolveQueuedCombo(EAnimBuildComboInput Input) const
{
	const FAnimBuildComboSpec* Current = FindCombo(CurrentComboId);
	if (!Current)
	{
		return NAME_None;
	}
	return Input == EAnimBuildComboInput::Heavy ? Current->NextHeavy : Current->NextLight;
}

bool UAnimBuildCombatComboComponent::StartCombo(FName ComboId)
{
	if (ComboId.IsNone())
	{
		ComboId = ComboData ? ComboData->InitialComboId : NAME_None;
		if (ComboId.IsNone() && ComboData && !ComboData->Combos.IsEmpty())
		{
			ComboId = ComboData->Combos[0].ComboId;
		}
	}
	const FAnimBuildComboSpec* Spec = FindCombo(ComboId);
	if (!Spec)
	{
		return false;
	}

	UAnimInstance* AnimInstance = GetAnimInstance();
	if (Spec->Montage && AnimInstance)
	{
		const bool bCanJumpToSection = CurrentMontage == Spec->Montage && !CurrentMontageSection.IsNone()
			&& !Spec->MontageSection.IsNone() && AnimInstance->Montage_IsPlaying(Spec->Montage);
		if (bCanJumpToSection)
		{
			AnimInstance->Montage_SetNextSection(CurrentMontageSection, Spec->MontageSection, Spec->Montage);
		}
		else if (AnimInstance->Montage_Play(Spec->Montage, 1.0f) <= 0.0f)
		{
			return false;
		}
		if (!Spec->MontageSection.IsNone())
		{
			AnimInstance->Montage_JumpToSection(Spec->MontageSection, Spec->Montage);
		}
		CurrentMontage = Spec->Montage;
		CurrentMontageSection = Spec->MontageSection;
	}

	const bool bWasQueued = bHasQueuedInput || !QueuedComboId.IsNone();
	CurrentComboId = Spec->ComboId;
	QueuedComboId = NAME_None;
	bHasQueuedInput = false;
	bInputBuffered = false;
	bInputWindowOpen = false;
	bInComboWindow = false;
	bEarlyMoveCancelWindowOpen = false;
	bCanMoveCancel = false;
	bHitTraceWindowOpen = false;
	InputWindowFramesRemaining = 0;
	EarlyMoveCancelFramesRemaining = 0;
	HitTraceFramesRemaining = 0;
	CurrentRootMotionScale = FMath::Max(0.0f, Spec->RootMotionScale);
	OnComboStepChanged.Broadcast(CurrentComboId, bWasQueued);
	return true;
}

bool UAnimBuildCombatComboComponent::TryAttack(FName InputType)
{
	const FString Normalized = InputType.ToString().ToLower();
	const bool bHeavy = Normalized == TEXT("heavy") || Normalized == TEXT("strong") || Normalized == TEXT("2");
	if (CurrentComboId.IsNone())
	{
		return StartCombo(NAME_None);
	}
	return QueueInput(bHeavy ? EAnimBuildComboInput::Heavy : EAnimBuildComboInput::Light);
}

bool UAnimBuildCombatComboComponent::AdvanceCombo(FName ComboId)
{
	return StartCombo(ComboId);
}

bool UAnimBuildCombatComboComponent::QueueInput(EAnimBuildComboInput Input)
{
	if (CurrentComboId.IsNone())
	{
		return StartCombo(NAME_None);
	}
	if (!CanAcceptInput())
	{
		return false;
	}

	QueuedInput = Input;
	bHasQueuedInput = true;
	bInputBuffered = true;
	QueuedComboId = ResolveQueuedCombo(Input);
	if (!QueuedComboId.IsNone() && bInputWindowOpen)
	{
		AdvanceQueuedCombo();
	}
	return true;
}

bool UAnimBuildCombatComboComponent::QueueLightInput()
{
	return QueueInput(EAnimBuildComboInput::Light);
}

bool UAnimBuildCombatComboComponent::QueueHeavyInput()
{
	return QueueInput(EAnimBuildComboInput::Heavy);
}

bool UAnimBuildCombatComboComponent::CanAcceptInput() const
{
	const FAnimBuildComboSpec* Current = FindCombo(CurrentComboId);
	return Current != nullptr && (bInputWindowOpen || Current->InputPreBufferWindowFrames > 0);
}

void UAnimBuildCombatComboComponent::AdvanceQueuedCombo()
{
	const FName Next = QueuedComboId;
	QueuedComboId = NAME_None;
	bHasQueuedInput = false;
	bInputBuffered = false;
	if (!Next.IsNone())
	{
		StartCombo(Next);
	}
}

void UAnimBuildCombatComboComponent::ResetCombo(bool bStopMontage)
{
	if (bStopMontage)
	{
		if (UAnimInstance* AnimInstance = GetAnimInstance(); AnimInstance && CurrentMontage && AnimInstance->Montage_IsPlaying(CurrentMontage))
		{
			AnimInstance->Montage_Stop(0.12f, CurrentMontage);
		}
	}
	CurrentComboId = NAME_None;
	QueuedComboId = NAME_None;
	bHasQueuedInput = false;
	bInputBuffered = false;
	bInputWindowOpen = false;
	bInComboWindow = false;
	bEarlyMoveCancelWindowOpen = false;
	bCanMoveCancel = false;
	bHitTraceWindowOpen = false;
	InputWindowFramesRemaining = 0;
	EarlyMoveCancelFramesRemaining = 0;
	HitTraceFramesRemaining = 0;
	CurrentMontage = nullptr;
	CurrentMontageSection = NAME_None;
	CurrentRootMotionScale = 1.0f;
}

void UAnimBuildCombatComboComponent::BeginInputWindow(FName ComboId, int32 WindowFrames)
{
	const FName ActiveId = ComboId.IsNone() ? CurrentComboId : ComboId;
	if (!ActiveId.IsNone() && ActiveId != CurrentComboId)
	{
		return;
	}
	bInputWindowOpen = true;
	bInComboWindow = true;
	InputWindowFramesRemaining = WindowFrames > 0 ? WindowFrames : (FindCombo(CurrentComboId) ? FindCombo(CurrentComboId)->InputPreBufferWindowFrames : 0);
	OnInputWindowOpened.Broadcast(CurrentComboId);
}

void UAnimBuildCombatComboComponent::EndInputWindow(FName ComboId)
{
	if (!ComboId.IsNone() && ComboId != CurrentComboId)
	{
		return;
	}
	bInputWindowOpen = false;
	bInComboWindow = false;
	InputWindowFramesRemaining = 0;
	OnInputWindowClosed.Broadcast(CurrentComboId);
	AdvanceQueuedCombo();
}

void UAnimBuildCombatComboComponent::BeginEarlyMoveCancel(FName ComboId, int32 WindowFrames)
{
	const FName ActiveId = ComboId.IsNone() ? CurrentComboId : ComboId;
	if (!ActiveId.IsNone() && ActiveId != CurrentComboId)
	{
		return;
	}
	bEarlyMoveCancelWindowOpen = true;
	bCanMoveCancel = true;
	EarlyMoveCancelFramesRemaining = WindowFrames > 0 ? WindowFrames : (FindCombo(CurrentComboId) ? FindCombo(CurrentComboId)->EarlyMoveCancelWindowFrames : 0);
}

void UAnimBuildCombatComboComponent::EndEarlyMoveCancel(FName ComboId)
{
	if (ComboId.IsNone() || ComboId == CurrentComboId)
	{
		bEarlyMoveCancelWindowOpen = false;
		bCanMoveCancel = false;
		EarlyMoveCancelFramesRemaining = 0;
	}
}

void UAnimBuildCombatComboComponent::BeginHitTraceWindow(FName ComboId, int32 WindowFrames)
{
	const FName ActiveId = ComboId.IsNone() ? CurrentComboId : ComboId;
	if (!ActiveId.IsNone() && ActiveId != CurrentComboId)
	{
		return;
	}
	bHitTraceWindowOpen = true;
	HitTraceFramesRemaining = WindowFrames > 0 ? WindowFrames : (FindCombo(CurrentComboId) ? FindCombo(CurrentComboId)->HitTraceWindowFrames : 0);
}

void UAnimBuildCombatComboComponent::EndHitTraceWindow(FName ComboId)
{
	if (ComboId.IsNone() || ComboId == CurrentComboId)
	{
		bHitTraceWindowOpen = false;
		HitTraceFramesRemaining = 0;
	}
}

void UAnimBuildCombatComboComponent::NotifyComboInputWindowBegin(FName ComboId, int32 WindowFrames)
{
	BeginInputWindow(ComboId, WindowFrames);
}

void UAnimBuildCombatComboComponent::NotifyComboInputWindowEnd(FName ComboId)
{
	EndInputWindow(ComboId);
}

void UAnimBuildCombatComboComponent::NotifyEarlyMoveCancelBegin(FName ComboId, int32 WindowFrames)
{
	BeginEarlyMoveCancel(ComboId, WindowFrames);
}

void UAnimBuildCombatComboComponent::NotifyEarlyMoveCancelEnd(FName ComboId)
{
	EndEarlyMoveCancel(ComboId);
}

void UAnimBuildCombatComboComponent::NotifyHitTraceWindowBegin(FName ComboId, int32 WindowFrames)
{
	BeginHitTraceWindow(ComboId, WindowFrames);
}

void UAnimBuildCombatComboComponent::NotifyHitTraceWindowEnd(FName ComboId)
{
	EndHitTraceWindow(ComboId);
}

void UAnimBuildCombatComboComponent::NotifyMontageSectionEnded(FName SectionName)
{
	if (!SectionName.IsNone() && SectionName != CurrentMontageSection)
	{
		return;
	}
	if (!QueuedComboId.IsNone())
	{
		AdvanceQueuedCombo();
	}
	else
	{
		ResetCombo(false);
	}
}

void UAnimBuildCombatComboComponent::CancelForMovement()
{
	if (bCanMoveCancel)
	{
		ResetCombo(true);
	}
}

void UAnimBuildCombatComboComponent::TickWindow(int32& RemainingFrames, bool& bWindowOpen, FName ComboId, float DeltaTime)
{
	if (!bWindowOpen || RemainingFrames <= 0)
	{
		return;
	}
	const int32 Frames = FMath::Max(1, FMath::RoundToInt(DeltaTime * (ComboData ? ComboData->FramesPerSecond : 60)));
	RemainingFrames = FMath::Max(0, RemainingFrames - Frames);
	if (RemainingFrames == 0)
	{
		bWindowOpen = false;
		if (ComboId == CurrentComboId && &RemainingFrames == &InputWindowFramesRemaining)
		{
			bInComboWindow = false;
			OnInputWindowClosed.Broadcast(CurrentComboId);
			AdvanceQueuedCombo();
		}
	}
}

void UAnimBuildCombatComboComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	TickWindow(InputWindowFramesRemaining, bInputWindowOpen, CurrentComboId, DeltaTime);
	TickWindow(EarlyMoveCancelFramesRemaining, bEarlyMoveCancelWindowOpen, CurrentComboId, DeltaTime);
	TickWindow(HitTraceFramesRemaining, bHitTraceWindowOpen, CurrentComboId, DeltaTime);
	bInputBuffered = bHasQueuedInput || !QueuedComboId.IsNone();
	bInComboWindow = bInputWindowOpen;
	bCanMoveCancel = bEarlyMoveCancelWindowOpen;

	if (CurrentMontage && (!GetAnimInstance() || !GetAnimInstance()->Montage_IsPlaying(CurrentMontage)) && !bInputWindowOpen)
	{
		ResetCombo(false);
	}
}

void UAnimBuildComboInputWindowNotify::NotifyBegin(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, float TotalDuration,
	const FAnimNotifyEventReference& EventReference)
{
	if (UAnimBuildCombatComboComponent* Component = FindComboComponent(MeshComp))
	{
		Component->NotifyComboInputWindowBegin(ComboId, WindowFrames);
	}
}

void UAnimBuildComboInputWindowNotify::NotifyEnd(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation,
	const FAnimNotifyEventReference& EventReference)
{
	if (UAnimBuildCombatComboComponent* Component = FindComboComponent(MeshComp))
	{
		Component->NotifyComboInputWindowEnd(ComboId);
	}
}

void UAnimBuildEarlyMoveCancelNotify::NotifyBegin(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, float TotalDuration,
	const FAnimNotifyEventReference& EventReference)
{
	if (UAnimBuildCombatComboComponent* Component = FindComboComponent(MeshComp))
	{
		Component->NotifyEarlyMoveCancelBegin(ComboId, WindowFrames);
	}
}

void UAnimBuildEarlyMoveCancelNotify::NotifyEnd(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation,
	const FAnimNotifyEventReference& EventReference)
{
	if (UAnimBuildCombatComboComponent* Component = FindComboComponent(MeshComp))
	{
		Component->NotifyEarlyMoveCancelEnd(ComboId);
	}
}

void UAnimBuildHitTraceWindowNotify::NotifyBegin(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, float TotalDuration,
	const FAnimNotifyEventReference& EventReference)
{
	if (UAnimBuildCombatComboComponent* Component = FindComboComponent(MeshComp))
	{
		Component->NotifyHitTraceWindowBegin(ComboId, WindowFrames);
	}
}

void UAnimBuildHitTraceWindowNotify::NotifyEnd(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation,
	const FAnimNotifyEventReference& EventReference)
{
	if (UAnimBuildCombatComboComponent* Component = FindComboComponent(MeshComp))
	{
		Component->NotifyHitTraceWindowEnd(ComboId);
	}
}
