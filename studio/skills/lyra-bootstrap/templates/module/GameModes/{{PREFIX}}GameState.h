// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "ModularGameState.h"

#include "{{PREFIX}}GameState.generated.h"

class U{{PREFIX}}ExperienceManagerComponent;

/** Modular game state that owns the experience manager. Game rules live in GameState components added by experiences. */
UCLASS(Config = Game)
class {{MODULE_API}} A{{PREFIX}}GameState : public AModularGameStateBase
{
	GENERATED_BODY()

public:
	A{{PREFIX}}GameState(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	U{{PREFIX}}ExperienceManagerComponent* GetExperienceManagerComponent() const { return ExperienceManagerComponent; }

private:
	UPROPERTY()
	TObjectPtr<U{{PREFIX}}ExperienceManagerComponent> ExperienceManagerComponent;
};
