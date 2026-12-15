// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonPlayerController.h"

#include "{{PREFIX}}PlayerController.generated.h"

class A{{PREFIX}}PlayerState;
class U{{PREFIX}}AbilitySystemComponent;

/** The player controller: after each frame's input it lets the ASC process ability input by tag. */
UCLASS(Config = Game, Meta = (ShortTooltip = "The base player controller class used by this project."))
class {{MODULE_API}} A{{PREFIX}}PlayerController : public ACommonPlayerController
{
	GENERATED_BODY()

public:
	A{{PREFIX}}PlayerController(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	UFUNCTION(BlueprintCallable, Category = "{{PREFIX}}|PlayerController")
	A{{PREFIX}}PlayerState* Get{{PREFIX}}PlayerState() const;

	UFUNCTION(BlueprintCallable, Category = "{{PREFIX}}|PlayerController")
	U{{PREFIX}}AbilitySystemComponent* Get{{PREFIX}}AbilitySystemComponent() const;

	//~ Begin APlayerController interface
	virtual void PostProcessInput(const float DeltaTime, const bool bGamePaused) override;
	//~ End APlayerController interface
};
