// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameFramework/HUD.h"

#include "{{PREFIX}}HUD.generated.h"

/**
 * An empty HUD actor that only exists as a receiver: the AddWidgets GameFeature action listens
 * for it and pushes layouts and extension widgets for its player. Draw nothing here.
 */
UCLASS(Config = Game)
class {{MODULE_API}} A{{PREFIX}}HUD : public AHUD
{
	GENERATED_BODY()

public:
	A{{PREFIX}}HUD(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

protected:
	//~ Begin AActor interface
	virtual void PreInitializeComponents() override;
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor interface
};
