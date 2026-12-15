// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/LocalPlayer.h"

#include "CommonLocalPlayer.generated.h"

class APawn;
class APlayerController;
class APlayerState;
class UPrimaryGameLayout;

/**
 * Local player that announces when its controller, player state and pawn arrive, so UI can bind
 * without polling. The project's local player derives from this.
 */
UCLASS(MinimalAPI, Config = Engine, Transient)
class UCommonLocalPlayer : public ULocalPlayer
{
	GENERATED_BODY()

public:
	DECLARE_MULTICAST_DELEGATE_TwoParams(FPlayerControllerSetDelegate, UCommonLocalPlayer* /*LocalPlayer*/, APlayerController* /*PlayerController*/);
	DECLARE_MULTICAST_DELEGATE_TwoParams(FPlayerStateSetDelegate, UCommonLocalPlayer* /*LocalPlayer*/, APlayerState* /*PlayerState*/);
	DECLARE_MULTICAST_DELEGATE_TwoParams(FPlayerPawnSetDelegate, UCommonLocalPlayer* /*LocalPlayer*/, APawn* /*Pawn*/);

	COMMONGAME_API UCommonLocalPlayer();

	/** Called when this player receives a player controller. */
	FPlayerControllerSetDelegate OnPlayerControllerSet;

	/** Called when this player's controller receives (or changes) its player state. */
	FPlayerStateSetDelegate OnPlayerStateSet;

	/** Called when this player's controller possesses (or loses) a pawn. */
	FPlayerPawnSetDelegate OnPlayerPawnSet;

	/** Calls Delegate now if the controller exists, and on every later change. */
	COMMONGAME_API FDelegateHandle CallAndRegister_OnPlayerControllerSet(FPlayerControllerSetDelegate::FDelegate Delegate);
	COMMONGAME_API FDelegateHandle CallAndRegister_OnPlayerStateSet(FPlayerStateSetDelegate::FDelegate Delegate);
	COMMONGAME_API FDelegateHandle CallAndRegister_OnPlayerPawnSet(FPlayerPawnSetDelegate::FDelegate Delegate);

	/** This player's root UI layout, from the active UI policy. */
	COMMONGAME_API UPrimaryGameLayout* GetRootUILayout() const;
};
