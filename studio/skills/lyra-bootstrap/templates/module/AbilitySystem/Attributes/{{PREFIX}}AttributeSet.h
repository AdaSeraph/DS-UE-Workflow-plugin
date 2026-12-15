// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "AttributeSet.h"

#include "{{PREFIX}}AttributeSet.generated.h"

class U{{PREFIX}}AbilitySystemComponent;

/**
 * Declares the usual getter/setter/initter helpers for one attribute:
 *   ATTRIBUTE_ACCESSORS(UMyHealthSet, Health)
 */
#define ATTRIBUTE_ACCESSORS(ClassName, PropertyName) \
	GAMEPLAYATTRIBUTE_PROPERTY_GETTER(ClassName, PropertyName) \
	GAMEPLAYATTRIBUTE_VALUE_GETTER(PropertyName) \
	GAMEPLAYATTRIBUTE_VALUE_SETTER(PropertyName) \
	GAMEPLAYATTRIBUTE_VALUE_INITTER(PropertyName)

/** Base attribute set. Health, combat and other sets derive from this in the stories that need them. */
UCLASS()
class {{MODULE_API}} U{{PREFIX}}AttributeSet : public UAttributeSet
{
	GENERATED_BODY()

public:
	U{{PREFIX}}AttributeSet();

	UWorld* GetWorld() const override;

	U{{PREFIX}}AbilitySystemComponent* Get{{PREFIX}}AbilitySystemComponent() const;
};
