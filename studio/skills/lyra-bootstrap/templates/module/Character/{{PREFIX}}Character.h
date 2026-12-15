// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "AbilitySystemInterface.h"
#include "GameplayTagAssetInterface.h"
#include "ModularCharacter.h"

#include "{{PREFIX}}Character.generated.h"

class UAbilitySystemComponent;
class U{{PREFIX}}AbilitySystemComponent;
class U{{PREFIX}}PawnExtensionComponent;

/**
 * The base character: a modular shell with a pawn extension component. Abilities come from the
 * player state's ASC; input and camera come from components (hero, camera) added in the pawn
 * Blueprint or by GameFeature actions — not from code here.
 */
UCLASS(Config = Game, Meta = (ShortTooltip = "The base character pawn class used by this project."))
class {{MODULE_API}} A{{PREFIX}}Character : public AModularCharacter, public IAbilitySystemInterface, public IGameplayTagAssetInterface
{
	GENERATED_BODY()

public:
	A{{PREFIX}}Character(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	UFUNCTION(BlueprintCallable, Category = "{{PREFIX}}|Character")
	U{{PREFIX}}AbilitySystemComponent* Get{{PREFIX}}AbilitySystemComponent() const;

	//~ Begin IAbilitySystemInterface
	virtual UAbilitySystemComponent* GetAbilitySystemComponent() const override;
	//~ End IAbilitySystemInterface

	//~ Begin IGameplayTagAssetInterface
	virtual void GetOwnedGameplayTags(FGameplayTagContainer& TagContainer) const override;
	virtual bool HasMatchingGameplayTag(FGameplayTag TagToCheck) const override;
	virtual bool HasAllMatchingGameplayTags(const FGameplayTagContainer& TagContainer) const override;
	virtual bool HasAnyMatchingGameplayTags(const FGameplayTagContainer& TagContainer) const override;
	//~ End IGameplayTagAssetInterface

protected:
	//~ Begin APawn interface
	virtual void PossessedBy(AController* NewController) override;
	virtual void UnPossessed() override;
	virtual void OnRep_Controller() override;
	virtual void OnRep_PlayerState() override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	//~ End APawn interface

	virtual void OnAbilitySystemInitialized();
	virtual void OnAbilitySystemUninitialized();

private:
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "{{PREFIX}}|Character", Meta = (AllowPrivateAccess = "true"))
	TObjectPtr<U{{PREFIX}}PawnExtensionComponent> PawnExtComponent;
};
