// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonLocalPlayer.h"

#include "{{PREFIX}}LocalPlayer.generated.h"

/**
 * The project's local player (LocalPlayerClassName in DefaultEngine.ini). Settings stories add the
 * local (machine) and shared (per-user save game) settings accessors here.
 */
UCLASS()
class {{MODULE_API}} U{{PREFIX}}LocalPlayer : public UCommonLocalPlayer
{
	GENERATED_BODY()

public:
	U{{PREFIX}}LocalPlayer();
};
