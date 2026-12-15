// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "AbilitySystemInterface.h"
#include "ModularPlayerState.h"

#include "{{PREFIX}}PlayerState.generated.h"

class UAbilitySystemComponent;
class U{{PREFIX}}AbilitySystemComponent;
class U{{PREFIX}}ExperienceDefinition;
class U{{PREFIX}}PawnData;

/**
 * Owns the player's ASC (so abilities and attributes survive respawn) and the player's PawnData.
 * Once the experience loads, the server sets PawnData and grants its ability sets here.
 */
UCLASS(Config = Game)
class {{MODULE_API}} A{{PREFIX}}PlayerState : public AModularPlayerState, public IAbilitySystemInterface
{
	GENERATED_BODY()

public:
	A{{PREFIX}}PlayerState(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	/** Extension event sent once PawnData's ability sets are granted (AddAbilities actions listen for it). */
	static const FName NAME_{{PREFIX}}AbilityReady;

	UFUNCTION(BlueprintCallable, Category = "{{PREFIX}}|PlayerState")
	U{{PREFIX}}AbilitySystemComponent* Get{{PREFIX}}AbilitySystemComponent() const { return AbilitySystemComponent; }

	//~ Begin IAbilitySystemInterface
	virtual UAbilitySystemComponent* GetAbilitySystemComponent() const override;
	//~ End IAbilitySystemInterface

	template <class T>
	const T* GetPawnData() const { return Cast<T>(PawnData); }

	/** Server: sets PawnData once and grants its ability sets. */
	void SetPawnData(const U{{PREFIX}}PawnData* InPawnData);

	//~ Begin AActor interface
	virtual void PostInitializeComponents() override;
	//~ End AActor interface

	//~ Begin UObject interface
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	//~ End UObject interface

protected:
	UFUNCTION()
	void OnRep_PawnData();

	UPROPERTY(ReplicatedUsing = OnRep_PawnData)
	TObjectPtr<const U{{PREFIX}}PawnData> PawnData;

private:
	void OnExperienceLoaded(const U{{PREFIX}}ExperienceDefinition* CurrentExperience);

	UPROPERTY(VisibleAnywhere, Category = "{{PREFIX}}|PlayerState")
	TObjectPtr<U{{PREFIX}}AbilitySystemComponent> AbilitySystemComponent;
};
