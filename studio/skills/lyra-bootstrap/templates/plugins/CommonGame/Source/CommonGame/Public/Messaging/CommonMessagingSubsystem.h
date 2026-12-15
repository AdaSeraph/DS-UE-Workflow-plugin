// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Subsystems/LocalPlayerSubsystem.h"

#include "CommonMessagingSubsystem.generated.h"

class UCommonGameDialogDescriptor;

/** How a dialog was closed. */
UENUM(BlueprintType)
enum class ECommonMessagingResult : uint8
{
	/** The "yes" / "ok" action. */
	Confirmed,
	/** The "no" action. */
	Declined,
	/** The "cancel" action or Back. */
	Cancelled,
	/** Closed by code, not by the player. */
	Killed,
	Unknown UMETA(Hidden)
};

DECLARE_DELEGATE_OneParam(FCommonMessagingResultDelegate, ECommonMessagingResult /*Result*/);

/**
 * Shows confirmation and error dialogs to one local player.
 *
 * The base class has no visuals: it logs and reports Killed. The project's subclass pushes its
 * dialog widgets to the UI.Layer.Modal layer; only the most-derived class is instantiated.
 */
UCLASS(MinimalAPI, Config = Game)
class UCommonMessagingSubsystem : public ULocalPlayerSubsystem
{
	GENERATED_BODY()

public:
	//~ Begin USubsystem interface
	COMMONGAME_API virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	//~ End USubsystem interface

	COMMONGAME_API virtual void ShowConfirmation(UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback = FCommonMessagingResultDelegate());
	COMMONGAME_API virtual void ShowError(UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback = FCommonMessagingResultDelegate());
};
