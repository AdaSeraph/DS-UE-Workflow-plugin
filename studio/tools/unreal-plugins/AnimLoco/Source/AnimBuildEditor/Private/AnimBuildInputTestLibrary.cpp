#include "AnimBuildInputTestLibrary.h"

#include "GameFramework/PlayerController.h"
#include "InputCoreTypes.h"
#include "InputKeyEventArgs.h"

bool UAnimBuildInputTestLibrary::SimulateKey(APlayerController* Controller, FName KeyName, const FString& Event, float Amount)
{
	const FKey Key(KeyName);
	if (!Controller || !Key.IsValid())
	{
		return false;
	}
	const EInputEvent InputEvent = Event == TEXT("Released") ? IE_Released : (Event == TEXT("Axis") ? IE_Axis : IE_Pressed);
	const float Depressed = InputEvent == IE_Released ? 0.f : Amount;
	return Controller->InputKey(FInputKeyEventArgs::CreateSimulated(Key, InputEvent, Depressed, InputEvent == IE_Axis ? 1 : -1));
}
