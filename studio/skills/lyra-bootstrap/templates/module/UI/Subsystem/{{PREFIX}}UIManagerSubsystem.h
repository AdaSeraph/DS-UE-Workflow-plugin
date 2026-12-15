// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Containers/Ticker.h"
#include "GameUIManagerSubsystem.h"

#include "{{PREFIX}}UIManagerSubsystem.generated.h"

/**
 * The project's UI manager. Its config section names the UI policy:
 *   [/Script/{{MODULE}}.{{PREFIX}}UIManagerSubsystem]
 *   DefaultUIPolicyClass=/Game/UI/B_{{PREFIX}}UIPolicy.B_{{PREFIX}}UIPolicy_C
 * It also hides each player's root layout while their HUD is hidden (the "showhud" command).
 */
UCLASS()
class {{MODULE_API}} U{{PREFIX}}UIManagerSubsystem : public UGameUIManagerSubsystem
{
	GENERATED_BODY()

public:
	U{{PREFIX}}UIManagerSubsystem();

	//~ Begin USubsystem interface
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	//~ End USubsystem interface

private:
	bool Tick(float DeltaTime);
	void SyncRootLayoutVisibilityToShowHUD();

	FTSTicker::FDelegateHandle TickHandle;
};
