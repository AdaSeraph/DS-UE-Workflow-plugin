#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimBuildTraversalLibrary.generated.h"

class UAnimMontage;

UCLASS()
class ANIMBUILDRUNTIME_API UAnimBuildTraversalLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Evaluates the project-02 MovementChooserParams context in a runtime Blueprint. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Traversal")
	static UAnimMontage* EvaluateTraversalChooser(
		UObject* Chooser,
		uint8 ParkourAction,
		uint8 Gait,
		float ObstacleHeight,
		float ObstacleDepth,
		float Speed);
};
