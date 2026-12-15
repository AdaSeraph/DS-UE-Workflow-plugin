// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Character/{{PREFIX}}Character.h"

#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"
#include "Character/{{PREFIX}}PawnExtensionComponent.h"
#include "GameFramework/CharacterMovementComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}Character)

A{{PREFIX}}Character::A{{PREFIX}}Character(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	PrimaryActorTick.bCanEverTick = false;
	PrimaryActorTick.bStartWithTickEnabled = false;

	// Third-person defaults: face the movement direction, not the camera.
	bUseControllerRotationPitch = false;
	bUseControllerRotationYaw = false;
	bUseControllerRotationRoll = false;
	if (UCharacterMovementComponent* Movement = GetCharacterMovement())
	{
		Movement->bOrientRotationToMovement = true;
		Movement->RotationRate = FRotator(0.0f, 720.0f, 0.0f);
	}

	PawnExtComponent = CreateDefaultSubobject<U{{PREFIX}}PawnExtensionComponent>(TEXT("PawnExtensionComponent"));
	PawnExtComponent->OnAbilitySystemInitialized_RegisterAndCall(FSimpleMulticastDelegate::FDelegate::CreateUObject(this, &ThisClass::OnAbilitySystemInitialized));
	PawnExtComponent->OnAbilitySystemUninitialized_Register(FSimpleMulticastDelegate::FDelegate::CreateUObject(this, &ThisClass::OnAbilitySystemUninitialized));
}

U{{PREFIX}}AbilitySystemComponent* A{{PREFIX}}Character::Get{{PREFIX}}AbilitySystemComponent() const
{
	return PawnExtComponent ? PawnExtComponent->Get{{PREFIX}}AbilitySystemComponent() : nullptr;
}

UAbilitySystemComponent* A{{PREFIX}}Character::GetAbilitySystemComponent() const
{
	return Get{{PREFIX}}AbilitySystemComponent();
}

void A{{PREFIX}}Character::GetOwnedGameplayTags(FGameplayTagContainer& TagContainer) const
{
	if (const U{{PREFIX}}AbilitySystemComponent* ASC = Get{{PREFIX}}AbilitySystemComponent())
	{
		ASC->GetOwnedGameplayTags(TagContainer);
	}
}

bool A{{PREFIX}}Character::HasMatchingGameplayTag(FGameplayTag TagToCheck) const
{
	const U{{PREFIX}}AbilitySystemComponent* ASC = Get{{PREFIX}}AbilitySystemComponent();
	return ASC && ASC->HasMatchingGameplayTag(TagToCheck);
}

bool A{{PREFIX}}Character::HasAllMatchingGameplayTags(const FGameplayTagContainer& TagContainer) const
{
	const U{{PREFIX}}AbilitySystemComponent* ASC = Get{{PREFIX}}AbilitySystemComponent();
	return ASC && ASC->HasAllMatchingGameplayTags(TagContainer);
}

bool A{{PREFIX}}Character::HasAnyMatchingGameplayTags(const FGameplayTagContainer& TagContainer) const
{
	const U{{PREFIX}}AbilitySystemComponent* ASC = Get{{PREFIX}}AbilitySystemComponent();
	return ASC && ASC->HasAnyMatchingGameplayTags(TagContainer);
}

void A{{PREFIX}}Character::PossessedBy(AController* NewController)
{
	Super::PossessedBy(NewController);
	PawnExtComponent->HandleControllerChanged();
}

void A{{PREFIX}}Character::UnPossessed()
{
	Super::UnPossessed();
	PawnExtComponent->HandleControllerChanged();
}

void A{{PREFIX}}Character::OnRep_Controller()
{
	Super::OnRep_Controller();
	PawnExtComponent->HandleControllerChanged();
}

void A{{PREFIX}}Character::OnRep_PlayerState()
{
	Super::OnRep_PlayerState();
	PawnExtComponent->HandlePlayerStateReplicated();
}

void A{{PREFIX}}Character::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	PawnExtComponent->SetupPlayerInputComponent();
}

void A{{PREFIX}}Character::OnAbilitySystemInitialized()
{
	// Health / death components initialize from the ASC here in the stories that add them.
}

void A{{PREFIX}}Character::OnAbilitySystemUninitialized()
{
}
