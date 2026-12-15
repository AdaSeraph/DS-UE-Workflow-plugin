// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameFramework/GameState.h"

#include "ModularGameState.generated.h"

/** GameStateBase that GameFeature plugins can extend; game rules live in UGameStateComponents on it. */
UCLASS(MinimalAPI, Blueprintable)
class AModularGameStateBase : public AGameStateBase
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularGameStateBase(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin AActor interface
	MODULARGAMEPLAYACTORS_API virtual void PreInitializeComponents() override;
	MODULARGAMEPLAYACTORS_API virtual void BeginPlay() override;
	MODULARGAMEPLAYACTORS_API virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor interface
};

/** Match-based GameState that also forwards match start/end to its UGameStateComponents. */
UCLASS(MinimalAPI, Blueprintable)
class AModularGameState : public AGameState
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularGameState(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin AActor interface
	MODULARGAMEPLAYACTORS_API virtual void PreInitializeComponents() override;
	MODULARGAMEPLAYACTORS_API virtual void BeginPlay() override;
	MODULARGAMEPLAYACTORS_API virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor interface

protected:
	//~ Begin AGameState interface
	MODULARGAMEPLAYACTORS_API virtual void HandleMatchHasStarted() override;
	MODULARGAMEPLAYACTORS_API virtual void HandleMatchHasEnded() override;
	//~ End AGameState interface
};
