// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CoreMinimal.h"

#include "CommonUserTypes.generated.h"

/** What a user is allowed to do. The minimal template only grants local play. */
UENUM(BlueprintType)
enum class ECommonUserPrivilege : uint8
{
	CanPlay,
	CanPlayOnline,
	CanCommunicateViaTextOnline,
	CanCommunicateViaVoiceOnline,
	CanUseUserGeneratedContent,
	CanUseCrossPlay,
	Invalid_Count UMETA(Hidden)
};

/** Where a user is in initialization. */
UENUM(BlueprintType)
enum class ECommonUserInitializationState : uint8
{
	/** No initialization has been requested. */
	Unknown,

	/** Initialization is in progress. */
	DoingInitialLogin,

	/** Initialization failed. */
	FailedToLogin,

	/** Ready for local play. */
	LoggedInLocalOnly,

	/** Ready for online play (online stories). */
	LoggedInOnline,

	/** Initialization is not possible for this user (no free local player slot, etc.). */
	Invalid
};

/** Which online context a request concerns. The minimal template only knows Game. */
UENUM(BlueprintType)
enum class ECommonUserOnlineContext : uint8
{
	Game,
	Default,
	Service,
	ServiceOrDefault,
	Platform,
	PlatformOrDefault,
	Invalid
};
