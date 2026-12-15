// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonActivatableWidget.h"

#include "{{PREFIX}}ActivatableWidget.generated.h"

/** The input mode a screen wants while it is the active one. */
UENUM(BlueprintType)
enum class E{{PREFIX}}WidgetInputMode : uint8
{
	/** Leave the input mode alone. */
	Default,

	/** Game and menu input together (an in-game overlay). */
	GameAndMenu,

	/** Game input only (the HUD). */
	Game,

	/** Menu input only; the game gets nothing. */
	Menu
};

/** Base for every screen pushed onto a UI layer: declares the input mode it needs. */
UCLASS(Abstract, Blueprintable)
class {{MODULE_API}} U{{PREFIX}}ActivatableWidget : public UCommonActivatableWidget
{
	GENERATED_BODY()

public:
	U{{PREFIX}}ActivatableWidget(const FObjectInitializer& ObjectInitializer);

	//~ Begin UCommonActivatableWidget interface
	virtual TOptional<FUIInputConfig> GetDesiredInputConfig() const override;
	//~ End UCommonActivatableWidget interface

protected:
	UPROPERTY(EditDefaultsOnly, Category = Input)
	E{{PREFIX}}WidgetInputMode InputConfig = E{{PREFIX}}WidgetInputMode::Default;

	/** Mouse capture while the game receives input. */
	UPROPERTY(EditDefaultsOnly, Category = Input)
	EMouseCaptureMode GameMouseCaptureMode = EMouseCaptureMode::CapturePermanently;
};
