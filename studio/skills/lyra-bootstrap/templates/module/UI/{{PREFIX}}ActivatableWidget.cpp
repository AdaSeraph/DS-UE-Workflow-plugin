// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "UI/{{PREFIX}}ActivatableWidget.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}ActivatableWidget)

U{{PREFIX}}ActivatableWidget::U{{PREFIX}}ActivatableWidget(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

TOptional<FUIInputConfig> U{{PREFIX}}ActivatableWidget::GetDesiredInputConfig() const
{
	switch (InputConfig)
	{
	case E{{PREFIX}}WidgetInputMode::GameAndMenu:
		return FUIInputConfig(ECommonInputMode::All, GameMouseCaptureMode);
	case E{{PREFIX}}WidgetInputMode::Game:
		return FUIInputConfig(ECommonInputMode::Game, GameMouseCaptureMode);
	case E{{PREFIX}}WidgetInputMode::Menu:
		return FUIInputConfig(ECommonInputMode::Menu, EMouseCaptureMode::NoCapture);
	case E{{PREFIX}}WidgetInputMode::Default:
	default:
		return TOptional<FUIInputConfig>();
	}
}
