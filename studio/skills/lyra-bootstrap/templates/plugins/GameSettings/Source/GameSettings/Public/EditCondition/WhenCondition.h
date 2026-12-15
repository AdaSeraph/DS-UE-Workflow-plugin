// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSettingFilterState.h"

/** An edit condition from a lambda: FWhenCondition([](const ULocalPlayer* LP, FGameSettingEditableState& State) { ... }). */
class GAMESETTINGS_API FWhenCondition : public FGameSettingEditCondition
{
public:
	using FInlineCondition = TFunction<void(const ULocalPlayer*, FGameSettingEditableState&)>;

	explicit FWhenCondition(FInlineCondition&& InCondition) : Condition(MoveTemp(InCondition)) {}

	virtual void GatherEditState(const ULocalPlayer* InLocalPlayer, FGameSettingEditableState& InOutEditState) const override
	{
		if (Condition)
		{
			Condition(InLocalPlayer, InOutEditState);
		}
	}

private:
	FInlineCondition Condition;
};
