// Data-driven combat combo playback shared by GASP, ALS, and hybrid characters.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimNotifies/AnimNotifyState.h"
#include "Components/ActorComponent.h"
#include "Engine/DataAsset.h"
#include "AnimBuildCombatCombo.generated.h"

class UAnimMontage;
class USkeletalMeshComponent;
struct FAnimNotifyEventReference;

UENUM(BlueprintType)
enum class EAnimBuildComboInput : uint8
{
	Light,
	Heavy
};

/** One authored step in a combo transition table. */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildComboSpec
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	FName ComboId = NAME_None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	FName NextLight = NAME_None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	FName NextHeavy = NAME_None;

	/** Number of animation frames during which the next input is accepted or pre-buffered. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Timing", meta = (ClampMin = "0"))
	int32 InputPreBufferWindowFrames = 0;

	/** Number of frames near recovery where locomotion may cancel the attack. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Timing", meta = (ClampMin = "0"))
	int32 EarlyMoveCancelWindowFrames = 0;

	/** Number of frames during which hit tracing is enabled. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Timing", meta = (ClampMin = "0"))
	int32 HitTraceWindowFrames = 0;

	/** Scale applied by the owning combat system when consuming montage root motion. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement", meta = (ClampMin = "0.0"))
	float RootMotionScale = 1.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	TObjectPtr<UAnimMontage> Montage = nullptr;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	FName MontageSection = NAME_None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	FName SlotName = FName(TEXT("FullBodyCombatSlot"));
};

/** Data asset consumed by UAnimBuildCombatComboComponent. */
UCLASS(BlueprintType)
class ANIMBUILDRUNTIME_API UAnimBuildCombatComboData : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	TArray<FAnimBuildComboSpec> Combos;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo", meta = (ClampMin = "1"))
	int32 FramesPerSecond = 60;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	FName InitialComboId = NAME_None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Slots")
	FName FullBodySlot = FName(TEXT("FullBodyCombatSlot"));

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Slots")
	FName UpperBodySlot = FName(TEXT("UpperBodyCombatSlot"));
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FAnimBuildComboStepEvent, FName, ComboId, bool, bWasQueued);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FAnimBuildComboWindowEvent, FName, ComboId);

/** Runtime owner for buffered input, montage section flow, and notify windows. */
UCLASS(ClassGroup = (AnimBuild), meta = (BlueprintSpawnableComponent, DisplayName = "BPC_CombatComboManager"))
class ANIMBUILDRUNTIME_API UAnimBuildCombatComboComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UAnimBuildCombatComboComponent();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	TObjectPtr<UAnimBuildCombatComboData> ComboData = nullptr;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	FName CurrentComboId = NAME_None;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	FName QueuedComboId = NAME_None;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	bool bInputWindowOpen = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	bool bEarlyMoveCancelWindowOpen = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	bool bHitTraceWindowOpen = false;

	// Blueprint-facing state names used by the authored BPC_CombatComboManager.
	// The window-specific fields above remain available for existing callers.
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	bool bInputBuffered = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	bool bInComboWindow = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	bool bCanMoveCancel = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "Combo")
	float CurrentRootMotionScale = 1.0f;

	UPROPERTY(BlueprintAssignable, Category = "Combo|Events")
	FAnimBuildComboStepEvent OnComboStepChanged;

	UPROPERTY(BlueprintAssignable, Category = "Combo|Events")
	FAnimBuildComboWindowEvent OnInputWindowOpened;

	UPROPERTY(BlueprintAssignable, Category = "Combo|Events")
	FAnimBuildComboWindowEvent OnInputWindowClosed;

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	bool StartCombo(FName ComboId);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	bool TryAttack(FName InputType);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	bool QueueInput(EAnimBuildComboInput Input);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	bool QueueLightInput();

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	bool QueueHeavyInput();

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	bool AdvanceCombo(FName ComboId);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	void ResetCombo(bool bStopMontage = true);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void NotifyComboInputWindowBegin(FName ComboId = NAME_None, int32 WindowFrames = 0);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void NotifyComboInputWindowEnd(FName ComboId = NAME_None);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void NotifyEarlyMoveCancelBegin(FName ComboId = NAME_None, int32 WindowFrames = 0);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void NotifyEarlyMoveCancelEnd(FName ComboId = NAME_None);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void NotifyHitTraceWindowBegin(FName ComboId = NAME_None, int32 WindowFrames = 0);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void NotifyHitTraceWindowEnd(FName ComboId = NAME_None);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	void NotifyMontageSectionEnded(FName SectionName);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo")
	void CancelForMovement();

	UFUNCTION(BlueprintPure, Category = "AnimBuild|CombatCombo")
	bool CanAcceptInput() const;

	UFUNCTION(BlueprintPure, Category = "AnimBuild|CombatCombo")
	bool IsMovementCancelAllowed() const { return bEarlyMoveCancelWindowOpen; }

	UFUNCTION(BlueprintPure, Category = "AnimBuild|CombatCombo")
	bool IsHitTraceWindowOpen() const { return bHitTraceWindowOpen; }

	UFUNCTION(BlueprintPure, Category = "AnimBuild|CombatCombo")
	float GetRootMotionScale() const { return CurrentRootMotionScale; }

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void BeginInputWindow(FName ComboId = NAME_None, int32 WindowFrames = 0);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void EndInputWindow(FName ComboId = NAME_None);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void BeginEarlyMoveCancel(FName ComboId = NAME_None, int32 WindowFrames = 0);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void EndEarlyMoveCancel(FName ComboId = NAME_None);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void BeginHitTraceWindow(FName ComboId = NAME_None, int32 WindowFrames = 0);

	UFUNCTION(BlueprintCallable, Category = "AnimBuild|CombatCombo|Notifies")
	void EndHitTraceWindow(FName ComboId = NAME_None);

	UFUNCTION(BlueprintPure, Category = "AnimBuild|CombatCombo")
	bool IsComboActive() const { return !CurrentComboId.IsNone(); }

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	virtual void BeginPlay() override;

private:
	const FAnimBuildComboSpec* FindCombo(FName ComboId) const;
	FName ResolveQueuedCombo(EAnimBuildComboInput Input) const;
	void AdvanceQueuedCombo();
	class UAnimInstance* GetAnimInstance() const;
	void TickWindow(int32& RemainingFrames, bool& bWindowOpen, FName ComboId, float DeltaTime);

	int32 InputWindowFramesRemaining = 0;
	int32 EarlyMoveCancelFramesRemaining = 0;
	int32 HitTraceFramesRemaining = 0;
	EAnimBuildComboInput QueuedInput = EAnimBuildComboInput::Light;
	bool bHasQueuedInput = false;
	TObjectPtr<UAnimMontage> CurrentMontage = nullptr;
	FName CurrentMontageSection = NAME_None;
};

/** Notify state that opens the next-input buffer. */
UCLASS(BlueprintType, meta = (DisplayName = "ANS_ComboInputWindow"))
class ANIMBUILDRUNTIME_API UAnimBuildComboInputWindowNotify : public UAnimNotifyState
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	FName ComboId = NAME_None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo", meta = (ClampMin = "0"))
	int32 WindowFrames = 0;

	virtual void NotifyBegin(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, float TotalDuration,
		const FAnimNotifyEventReference& EventReference) override;
	virtual void NotifyEnd(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation,
		const FAnimNotifyEventReference& EventReference) override;
	virtual FString GetNotifyName_Implementation() const override { return TEXT("ANS_ComboInputWindow"); }
};

/** Alias with the authored ANS name for reflection and Python class paths. */
UCLASS(BlueprintType, meta = (DisplayName = "ANS_ComboInputWindow"))
class ANIMBUILDRUNTIME_API UAnimBuildANS_ComboInputWindow : public UAnimBuildComboInputWindowNotify
{
	GENERATED_BODY()
};

/** Notify state that enables an early movement cancel. */
UCLASS(BlueprintType, meta = (DisplayName = "ANS_EarlyMoveCancel"))
class ANIMBUILDRUNTIME_API UAnimBuildEarlyMoveCancelNotify : public UAnimNotifyState
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	FName ComboId = NAME_None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo", meta = (ClampMin = "0"))
	int32 WindowFrames = 0;

	virtual void NotifyBegin(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, float TotalDuration,
		const FAnimNotifyEventReference& EventReference) override;
	virtual void NotifyEnd(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation,
		const FAnimNotifyEventReference& EventReference) override;
	virtual FString GetNotifyName_Implementation() const override { return TEXT("ANS_EarlyMoveCancel"); }
};

UCLASS(BlueprintType, meta = (DisplayName = "ANS_EarlyMoveCancel"))
class ANIMBUILDRUNTIME_API UAnimBuildANS_EarlyMoveCancel : public UAnimBuildEarlyMoveCancelNotify
{
	GENERATED_BODY()
};

/** Notify state that enables hit tracing for an attack window. */
UCLASS(BlueprintType, meta = (DisplayName = "ANS_HitTraceWindow"))
class ANIMBUILDRUNTIME_API UAnimBuildHitTraceWindowNotify : public UAnimNotifyState
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	FName ComboId = NAME_None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo", meta = (ClampMin = "0"))
	int32 WindowFrames = 0;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Combo")
	FName TraceProfile = FName(TEXT("Combat"));

	virtual void NotifyBegin(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation, float TotalDuration,
		const FAnimNotifyEventReference& EventReference) override;
	virtual void NotifyEnd(USkeletalMeshComponent* MeshComp, UAnimSequenceBase* Animation,
		const FAnimNotifyEventReference& EventReference) override;
	virtual FString GetNotifyName_Implementation() const override { return TEXT("ANS_HitTraceWindow"); }
};

UCLASS(BlueprintType, meta = (DisplayName = "ANS_HitTraceWindow"))
class ANIMBUILDRUNTIME_API UAnimBuildANS_HitTraceWindow : public UAnimBuildHitTraceWindowNotify
{
	GENERATED_BODY()
};
