// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Player/{{PREFIX}}PlayerController.h"

#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"
#include "Player/{{PREFIX}}PlayerState.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}PlayerController)

A{{PREFIX}}PlayerController::A{{PREFIX}}PlayerController(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

A{{PREFIX}}PlayerState* A{{PREFIX}}PlayerController::Get{{PREFIX}}PlayerState() const
{
	return CastChecked<A{{PREFIX}}PlayerState>(PlayerState, ECastCheckedType::NullAllowed);
}

U{{PREFIX}}AbilitySystemComponent* A{{PREFIX}}PlayerController::Get{{PREFIX}}AbilitySystemComponent() const
{
	const A{{PREFIX}}PlayerState* PS = Get{{PREFIX}}PlayerState();
	return PS ? PS->Get{{PREFIX}}AbilitySystemComponent() : nullptr;
}

void A{{PREFIX}}PlayerController::PostProcessInput(const float DeltaTime, const bool bGamePaused)
{
	if (U{{PREFIX}}AbilitySystemComponent* ASC = Get{{PREFIX}}AbilitySystemComponent())
	{
		ASC->ProcessAbilityInput(DeltaTime, bGamePaused);
	}
	Super::PostProcessInput(DeltaTime, bGamePaused);
}
