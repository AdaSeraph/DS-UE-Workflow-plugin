// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonGameInstance.h"

#include "{{PREFIX}}GameInstance.generated.h"

/** The project's game instance: registers the init-state chain every modular component follows. */
UCLASS(Config = Game)
class {{MODULE_API}} U{{PREFIX}}GameInstance : public UCommonGameInstance
{
	GENERATED_BODY()

public:
	U{{PREFIX}}GameInstance(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

protected:
	//~ Begin UGameInstance interface
	virtual void Init() override;
	//~ End UGameInstance interface
};
