#include "AnimBuildInputTestLibrary.h"

#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerInput.h"
#include "GenericPlatform/GenericPlatformInputDeviceMapper.h"
#include "InputCoreTypes.h"
#include "InputKeyEventArgs.h"

namespace
{
	FInputDeviceId ResolveControllerInputDevice(const APlayerController* Controller)
	{
		if (Controller)
		{
			const FInputDeviceId UserDevice = IPlatformInputDeviceMapper::Get().GetPrimaryInputDeviceForUser(Controller->GetPlatformUserId());
			if (UserDevice.IsValid())
			{
				return UserDevice;
			}
		}
		return IPlatformInputDeviceMapper::Get().GetDefaultInputDevice();
	}
}

bool UAnimBuildInputTestLibrary::SimulateKey(APlayerController* Controller, FName KeyName, const FString& Event, float Amount)
{
	const FKey Key(KeyName);
	if (!Controller || !Key.IsValid())
	{
		return false;
	}
	const EInputEvent InputEvent = Event == TEXT("Released") ? IE_Released : (Event == TEXT("Axis") ? IE_Axis : IE_Pressed);
	const float Depressed = InputEvent == IE_Released ? 0.f : Amount;
	const int32 NumSamples = (InputEvent == IE_Axis || Key.IsAnalog()) ? 1 : -1;
	const FInputDeviceId DeviceId = ResolveControllerInputDevice(Controller);
	const bool bHandled = Controller->InputKey(FInputKeyEventArgs::CreateSimulated(Key, InputEvent, Depressed, NumSamples, DeviceId));
	return bHandled || (Key.IsAnalog() && Controller->PlayerInput != nullptr);
}

bool UAnimBuildInputTestLibrary::SimulateMouseDelta(APlayerController* Controller, float DeltaX, float DeltaY)
{
	if (!Controller)
	{
		return false;
	}
	bool bAny = false;
	const FInputDeviceId DeviceId = ResolveControllerInputDevice(Controller);
	if (!FMath::IsNearlyZero(DeltaX))
	{
		Controller->InputKey(FInputKeyEventArgs::CreateSimulated(EKeys::MouseX, IE_Axis, DeltaX, 1, DeviceId));
		bAny = true;
	}
	if (!FMath::IsNearlyZero(DeltaY))
	{
		Controller->InputKey(FInputKeyEventArgs::CreateSimulated(EKeys::MouseY, IE_Axis, DeltaY, 1, DeviceId));
		bAny = true;
	}
	return bAny || (Controller->PlayerInput != nullptr);
}
