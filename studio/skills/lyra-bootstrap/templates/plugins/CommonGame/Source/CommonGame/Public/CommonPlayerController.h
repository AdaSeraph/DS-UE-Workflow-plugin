// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "ModularPlayerController.h"

#include "CommonPlayerController.generated.h"

/** Modular player controller that feeds UCommonLocalPlayer's controller / state / pawn events. */
UCLASS(MinimalAPI, Config = Game)
class ACommonPlayerController : public AModularPlayerController
{
	GENERATED_BODY()

public:
	COMMONGAME_API ACommonPlayerController(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin APlayerController interface
	COMMONGAME_API virtual void ReceivedPlayer() override;
	COMMONGAME_API virtual void SetPawn(APawn* InPawn) override;
	COMMONGAME_API virtual void OnPossess(APawn* APawn) override;
	COMMONGAME_API virtual void OnUnPossess() override;
	//~ End APlayerController interface

protected:
	//~ Begin AController interface
	COMMONGAME_API virtual void OnRep_PlayerState() override;
	//~ End AController interface
};
