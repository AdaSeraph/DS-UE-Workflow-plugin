// Cross-architecture reflection adapter for AnimLoco: detects ALS / ALS-Refactored / GASP / GASPALS / GASP-ALS-R,
// resolves UserDefinedEnum DisplayNames, inspects CMC & Mover 2.0 components (including MovementModes & SharedSettings),
// and discovers Mover modes/transitions/layered moves by UClass inheritance without compile-time plugin dependencies.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoAdapterLibrary.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoAdapterLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Ensures AssetRegistry has finished scanning all project and plugin content mounts (critical in commandlets and early editor startup). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Adapter")
	static void EnsureAssetRegistryReady();

	/** Detects open project animation architecture(s), L2-L5 summary, and entry assets (including Mover characters/modes). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Adapter")
	static FString DetectArchitectureToJson(const TArray<FString>& ContentRoots);

	/** Resolves a UEnum or UUserDefinedEnum asset/class path into InternalName <-> DisplayName JSON tables. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Adapter")
	static FString DumpEnumDisplayNamesToJson(const FString& EnumAssetOrClassPath);

	/** Inspects Character/Pawn CDO, CMC, SkeletalMesh, and MoverComponent (MovementModes + SharedSettings) via reflection. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Adapter")
	static FString InspectCharacterMovementToJson(const FString& CharacterBlueprintPath);

	/** Discovers both Blueprint and Native C++ Mover MovementModes, Transitions, and LayeredMoves via UClass inheritance. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Adapter")
	static FString InspectMoverAssetsToJson(const TArray<FString>& ContentRoots);
};
