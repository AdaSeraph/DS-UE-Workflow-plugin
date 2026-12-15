// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameFramework/PlayerController.h"

#include "ModularPlayerController.generated.h"

/** PlayerController that GameFeature plugins can extend; forwards player events to its UControllerComponents. */
UCLASS(MinimalAPI, Blueprintable)
class AModularPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	MODULARGAMEPLAYACTORS_API AModularPlayerController(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin AActor interface
	MODULARGAMEPLAYACTORS_API virtual void PreInitializeComponents() override;
	MODULARGAMEPLAYACTORS_API virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor interface

	//~ Begin APlayerController interface
	MODULARGAMEPLAYACTORS_API virtual void ReceivedPlayer() override;
	MODULARGAMEPLAYACTORS_API virtual void PlayerTick(float DeltaTime) override;
	//~ End APlayerController interface
};
