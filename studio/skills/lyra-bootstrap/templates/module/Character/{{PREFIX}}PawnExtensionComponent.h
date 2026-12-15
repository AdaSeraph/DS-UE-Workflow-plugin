// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Components/GameFrameworkInitStateInterface.h"
#include "Components/PawnComponent.h"

#include "{{PREFIX}}PawnExtensionComponent.generated.h"

class U{{PREFIX}}AbilitySystemComponent;
class U{{PREFIX}}PawnData;

/**
 * Coordinates a pawn's initialization: holds its PawnData and its ASC link, and drives the
 * init-state chain (Spawned → DataAvailable → DataInitialized → GameplayReady) that every other
 * feature component on the pawn waits on. Exactly one per pawn.
 */
UCLASS()
class {{MODULE_API}} U{{PREFIX}}PawnExtensionComponent : public UPawnComponent, public IGameFrameworkInitStateInterface
{
	GENERATED_BODY()

public:
	U{{PREFIX}}PawnExtensionComponent(const FObjectInitializer& ObjectInitializer);

	/** The feature name this component registers its init state under. */
	static const FName NAME_ActorFeatureName;

	//~ Begin IGameFrameworkInitStateInterface
	virtual FName GetFeatureName() const override { return NAME_ActorFeatureName; }
	virtual bool CanChangeInitState(UGameFrameworkComponentManager* Manager, FGameplayTag CurrentState, FGameplayTag DesiredState) const override;
	virtual void HandleChangeInitState(UGameFrameworkComponentManager* Manager, FGameplayTag CurrentState, FGameplayTag DesiredState) override;
	virtual void OnActorInitStateChanged(const FActorInitStateChangedParams& Params) override;
	virtual void CheckDefaultInitialization() override;
	//~ End IGameFrameworkInitStateInterface

	UFUNCTION(BlueprintPure, Category = "{{PREFIX}}|Pawn")
	static U{{PREFIX}}PawnExtensionComponent* FindPawnExtensionComponent(const AActor* Actor) { return Actor ? Actor->FindComponentByClass<U{{PREFIX}}PawnExtensionComponent>() : nullptr; }

	template <class T>
	const T* GetPawnData() const { return Cast<T>(PawnData); }

	/** Server: sets the pawn data once (the game mode does this at spawn). */
	void SetPawnData(const U{{PREFIX}}PawnData* InPawnData);

	UFUNCTION(BlueprintPure, Category = "{{PREFIX}}|Pawn")
	U{{PREFIX}}AbilitySystemComponent* Get{{PREFIX}}AbilitySystemComponent() const { return AbilitySystemComponent; }

	/** Makes this pawn the avatar of InASC (owned by InOwnerActor, usually the player state). */
	void InitializeAbilitySystem(U{{PREFIX}}AbilitySystemComponent* InASC, AActor* InOwnerActor);

	/** Releases the ASC; called when the pawn is removed or another pawn takes the avatar slot. */
	void UninitializeAbilitySystem();

	/** Forwarded by the pawn so the init chain re-evaluates. */
	void HandleControllerChanged();
	void HandlePlayerStateReplicated();
	void SetupPlayerInputComponent();

	/** Calls Delegate now if the ASC is initialized, and on every later initialization. */
	void OnAbilitySystemInitialized_RegisterAndCall(FSimpleMulticastDelegate::FDelegate Delegate);
	void OnAbilitySystemUninitialized_Register(FSimpleMulticastDelegate::FDelegate Delegate);

	//~ Begin UObject interface
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	//~ End UObject interface

protected:
	//~ Begin UActorComponent interface
	virtual void OnRegister() override;
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End UActorComponent interface

	UFUNCTION()
	void OnRep_PawnData();

	FSimpleMulticastDelegate OnAbilitySystemInitialized;
	FSimpleMulticastDelegate OnAbilitySystemUninitialized;

	UPROPERTY(EditInstanceOnly, ReplicatedUsing = OnRep_PawnData, Category = "{{PREFIX}}|Pawn")
	TObjectPtr<const U{{PREFIX}}PawnData> PawnData;

	UPROPERTY(Transient)
	TObjectPtr<U{{PREFIX}}AbilitySystemComponent> AbilitySystemComponent;
};
