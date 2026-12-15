// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameFramework/GameMode.h"

#include "ModularGameMode.generated.h"

/** GameModeBase whose default classes are the modular actors, so every spawned framework actor is a component receiver. */
UCLASS(MinimalAPI, Blueprintable)
class AModularGameModeBase : public AGameModeBase
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularGameModeBase(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());
};

/** Match-based GameMode variant of AModularGameModeBase. */
UCLASS(MinimalAPI, Blueprintable)
class AModularGameMode : public AGameMode
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularGameMode(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());
};
