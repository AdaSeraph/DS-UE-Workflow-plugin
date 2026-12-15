// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Input/{{PREFIX}}InputConfig.h"

#include "InputAction.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}InputConfig)

namespace {{PREFIX}}InputConfig
{
	static const UInputAction* FindActionForTag(const TArray<F{{PREFIX}}InputAction>& Actions, const FGameplayTag& InputTag, bool bLogNotFound, const UObject* Owner)
	{
		for (const F{{PREFIX}}InputAction& Action : Actions)
		{
			if (Action.InputAction && Action.InputTag == InputTag)
			{
				return Action.InputAction;
			}
		}

		if (bLogNotFound)
		{
			UE_LOG(Log{{PREFIX}}, Error, TEXT("No input action for tag [%s] on input config [%s]."), *InputTag.ToString(), *GetNameSafe(Owner));
		}
		return nullptr;
	}
}

const UInputAction* U{{PREFIX}}InputConfig::FindNativeInputActionForTag(const FGameplayTag& InputTag, bool bLogNotFound) const
{
	return {{PREFIX}}InputConfig::FindActionForTag(NativeInputActions, InputTag, bLogNotFound, this);
}

const UInputAction* U{{PREFIX}}InputConfig::FindAbilityInputActionForTag(const FGameplayTag& InputTag, bool bLogNotFound) const
{
	return {{PREFIX}}InputConfig::FindActionForTag(AbilityInputActions, InputTag, bLogNotFound, this);
}
