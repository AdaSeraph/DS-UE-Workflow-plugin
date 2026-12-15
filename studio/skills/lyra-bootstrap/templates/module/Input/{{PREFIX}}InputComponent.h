// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "EnhancedInputComponent.h"
#include "Input/{{PREFIX}}InputConfig.h"

#include "{{PREFIX}}InputComponent.generated.h"

/**
 * The project's input component (DefaultInputComponentClass in DefaultInput.ini). Binds native
 * actions to handlers by tag, and ability actions to "tag pressed / released" calls.
 */
UCLASS(Config = Input)
class {{MODULE_API}} U{{PREFIX}}InputComponent : public UEnhancedInputComponent
{
	GENERATED_BODY()

public:
	U{{PREFIX}}InputComponent(const FObjectInitializer& ObjectInitializer);

	/** Binds the native action tagged InputTag in InputConfig to Func. */
	template <class UserClass, typename FuncType>
	void BindNativeAction(const U{{PREFIX}}InputConfig* InputConfig, const FGameplayTag& InputTag, ETriggerEvent TriggerEvent, UserClass* Object, FuncType Func, bool bLogIfNotFound);

	/** Binds every ability action: Triggered → PressedFunc(Tag), Completed → ReleasedFunc(Tag). */
	template <class UserClass, typename PressedFuncType, typename ReleasedFuncType>
	void BindAbilityActions(const U{{PREFIX}}InputConfig* InputConfig, UserClass* Object, PressedFuncType PressedFunc, ReleasedFuncType ReleasedFunc, TArray<uint32>& BindHandles);

	/** Removes bindings made by BindAbilityActions. */
	void RemoveBinds(TArray<uint32>& BindHandles);
};

template <class UserClass, typename FuncType>
void U{{PREFIX}}InputComponent::BindNativeAction(const U{{PREFIX}}InputConfig* InputConfig, const FGameplayTag& InputTag, ETriggerEvent TriggerEvent, UserClass* Object, FuncType Func, bool bLogIfNotFound)
{
	check(InputConfig);
	if (const UInputAction* Action = InputConfig->FindNativeInputActionForTag(InputTag, bLogIfNotFound))
	{
		BindAction(Action, TriggerEvent, Object, Func);
	}
}

template <class UserClass, typename PressedFuncType, typename ReleasedFuncType>
void U{{PREFIX}}InputComponent::BindAbilityActions(const U{{PREFIX}}InputConfig* InputConfig, UserClass* Object, PressedFuncType PressedFunc, ReleasedFuncType ReleasedFunc, TArray<uint32>& BindHandles)
{
	check(InputConfig);
	for (const F{{PREFIX}}InputAction& Action : InputConfig->AbilityInputActions)
	{
		if (Action.InputAction && Action.InputTag.IsValid())
		{
			if (PressedFunc)
			{
				BindHandles.Add(BindAction(Action.InputAction, ETriggerEvent::Triggered, Object, PressedFunc, Action.InputTag).GetHandle());
			}
			if (ReleasedFunc)
			{
				BindHandles.Add(BindAction(Action.InputAction, ETriggerEvent::Completed, Object, ReleasedFunc, Action.InputTag).GetHandle());
			}
		}
	}
}
