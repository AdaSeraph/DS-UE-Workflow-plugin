// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "AbilitySystem/Attributes/{{PREFIX}}AttributeSet.h"

#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}AttributeSet)

U{{PREFIX}}AttributeSet::U{{PREFIX}}AttributeSet()
{
}

UWorld* U{{PREFIX}}AttributeSet::GetWorld() const
{
	const UObject* Outer = GetOuter();
	return Outer ? Outer->GetWorld() : nullptr;
}

U{{PREFIX}}AbilitySystemComponent* U{{PREFIX}}AttributeSet::Get{{PREFIX}}AbilitySystemComponent() const
{
	return Cast<U{{PREFIX}}AbilitySystemComponent>(GetOwningAbilitySystemComponent());
}
