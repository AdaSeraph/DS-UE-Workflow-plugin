// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameModes/{{PREFIX}}GameState.h"

#include "GameModes/{{PREFIX}}ExperienceManagerComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}GameState)

A{{PREFIX}}GameState::A{{PREFIX}}GameState(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	PrimaryActorTick.bCanEverTick = false;
	ExperienceManagerComponent = CreateDefaultSubobject<U{{PREFIX}}ExperienceManagerComponent>(TEXT("ExperienceManagerComponent"));
}
