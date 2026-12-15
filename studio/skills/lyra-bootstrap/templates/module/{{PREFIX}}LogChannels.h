// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Logging/LogMacros.h"

class UObject;

{{MODULE_API}} DECLARE_LOG_CATEGORY_EXTERN(Log{{PREFIX}}, Log, All);
{{MODULE_API}} DECLARE_LOG_CATEGORY_EXTERN(Log{{PREFIX}}Experience, Log, All);
{{MODULE_API}} DECLARE_LOG_CATEGORY_EXTERN(Log{{PREFIX}}AbilitySystem, Log, All);

/** "Client 1", "Server", "Standalone"... for the world ContextObject lives in. Useful in multiplayer logs. */
{{MODULE_API}} FString GetClientServerContextString(UObject* ContextObject = nullptr);
