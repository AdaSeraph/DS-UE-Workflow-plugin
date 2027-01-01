// Input for PIE acceptance tests: feeds simulated key events to a player controller, the path a real key press takes
// after the viewport (player input -> Enhanced Input mappings -> actions -> the pawn's bindings). Not exposed to
// Python in 5.8 otherwise.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimBuildInputTestLibrary.generated.h"

class APlayerController;

UCLASS()
class ANIMBUILDEDITOR_API UAnimBuildInputTestLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	 * A key event by key name (EKeys names: "W", "SpaceBar", "LeftMouseButton", "MouseX", "Gamepad_LeftX", ...).
	 * Event: "Pressed", "Released" or "Axis" (Amount is the axis value or delta). Returns whether the controller
	 * handled it; false for an unknown key name.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Test")
	static bool SimulateKey(APlayerController* Controller, FName KeyName, const FString& Event, float Amount = 1.f);

	/**
	 * Injects real MouseX and MouseY axis deltas into PlayerController->InputKey so legacy
	 * GetInputMouseDelta / InputAxis and EnhancedInput Mouse2D actions respond identically during PIE.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Test")
	static bool SimulateMouseDelta(APlayerController* Controller, float DeltaX, float DeltaY);
};
