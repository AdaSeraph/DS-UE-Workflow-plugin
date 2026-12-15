// Reflection-only bridge for Mover 2.0 and GameplayAbilities editor assets.
// The implementation intentionally avoids compile-time plugin dependencies.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoMoverGasLibrary.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoMoverGasLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|MoverGAS")
	static FString ConfigureMoverComponent(const FString& CharacterBlueprintPath, const FString& ConfigurationJson, bool bDryRun = true);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|MoverGAS")
	static FString CreateMoverModeOrTransitionBlueprint(
		const FString& PackagePath,
		const FString& AssetName,
		const FString& ParentClassPath,
		bool bTransition = false,
		const FString& ConfigurationJson = TEXT("{}"),
		bool bDryRun = true);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|MoverGAS")
	static FString CreateGameplayAbilityBlueprint(
		const FString& PackagePath,
		const FString& AssetName,
		const FString& ConfigurationJson = TEXT("{}"),
		bool bDryRun = true);

	UFUNCTION(BlueprintCallable, Category = "AnimLoco|MoverGAS")
	static FString SpawnLatentTaskNode(
		const FString& AbilityBlueprintPath,
		const FString& TaskClassPath,
		const FString& FunctionName,
		const FString& ConfigurationJson = TEXT("{}"),
		bool bDryRun = true);

	UFUNCTION(BlueprintPure, Category = "AnimLoco|MoverGAS")
	static FString ResolveReflectedClassPath(const FString& CandidateClassPath);
};
