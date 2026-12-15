// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Components/GameFrameworkInitStateInterface.h"
#include "Components/PawnComponent.h"
#include "GameplayTagContainer.h"
#include "Input/{{PREFIX}}InputConfig.h"

#include "{{PREFIX}}HeroComponent.generated.h"

class UInputComponent;
class U{{PREFIX}}InputConfig;
struct FInputActionValue;

/**
 * Makes a pawn player-controllable: once the pawn extension reaches DataInitialized it links the
 * player state's ASC to the pawn and binds input from PawnData's input config. Add it to player
 * pawn Blueprints (not to AI-only pawns).
 */
UCLASS(Blueprintable, Meta = (BlueprintSpawnableComponent))
class {{MODULE_API}} U{{PREFIX}}HeroComponent : public UPawnComponent, public IGameFrameworkInitStateInterface
{
	GENERATED_BODY()

public:
	U{{PREFIX}}HeroComponent(const FObjectInitializer& ObjectInitializer);

	UFUNCTION(BlueprintPure, Category = "{{PREFIX}}|Hero")
	static U{{PREFIX}}HeroComponent* FindHeroComponent(const AActor* Actor) { return Actor ? Actor->FindComponentByClass<U{{PREFIX}}HeroComponent>() : nullptr; }

	/** Binds an extra input config (from a GameFeature action) while it is active. */
	void AddAdditionalInputConfig(const U{{PREFIX}}InputConfig* InputConfig);
	void RemoveAdditionalInputConfig(const U{{PREFIX}}InputConfig* InputConfig);

	/** True once player input has been bound; GameFeature input actions wait for it. */
	bool IsReadyToBindInputs() const { return bReadyToBindInputs; }

	/** Extension event sent to the pawn and controller when GameFeature input may be bound. */
	static const FName NAME_BindInputsNow;

	/** The feature name this component registers its init state under. */
	static const FName NAME_ActorFeatureName;

	//~ Begin IGameFrameworkInitStateInterface
	virtual FName GetFeatureName() const override { return NAME_ActorFeatureName; }
	virtual bool CanChangeInitState(UGameFrameworkComponentManager* Manager, FGameplayTag CurrentState, FGameplayTag DesiredState) const override;
	virtual void HandleChangeInitState(UGameFrameworkComponentManager* Manager, FGameplayTag CurrentState, FGameplayTag DesiredState) override;
	virtual void OnActorInitStateChanged(const FActorInitStateChangedParams& Params) override;
	virtual void CheckDefaultInitialization() override;
	//~ End IGameFrameworkInitStateInterface

protected:
	//~ Begin UActorComponent interface
	virtual void OnRegister() override;
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End UActorComponent interface

	virtual void InitializePlayerInput(UInputComponent* PlayerInputComponent);

	void Input_AbilityInputTagPressed(FGameplayTag InputTag);
	void Input_AbilityInputTagReleased(FGameplayTag InputTag);
	void Input_Move(const FInputActionValue& InputActionValue);
	void Input_LookMouse(const FInputActionValue& InputActionValue);
	void Input_LookStick(const FInputActionValue& InputActionValue);

	/** Mapping contexts added for the owning local player when input is initialized. */
	UPROPERTY(EditAnywhere, Category = Input)
	TArray<F{{PREFIX}}InputMappingContextAndPriority> DefaultInputMappings;

	/** Gamepad look rates, degrees per second at full deflection. */
	UPROPERTY(EditAnywhere, Category = Input)
	float LookYawRate = 300.0f;

	UPROPERTY(EditAnywhere, Category = Input)
	float LookPitchRate = 165.0f;

	bool bReadyToBindInputs = false;

private:
	/** Bind handles per additional input config (configs are kept alive by the GameFeature action that added them). */
	TMap<const U{{PREFIX}}InputConfig*, TArray<uint32>> AdditionalBindHandles;
};
