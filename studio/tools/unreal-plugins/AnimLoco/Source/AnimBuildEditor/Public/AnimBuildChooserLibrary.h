// Read, evaluate (dry-run), and build Chooser tables from Python / MCP Toolsets:
// their context, columns, rows and results are FInstancedStruct arrays that UE 5.8 does not expose to scripting.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimBuildChooserLibrary.generated.h"

class UChooserTable;
class UEnum;

UCLASS()
class ANIMBUILDEDITOR_API UAnimBuildChooserLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Creates (or empties) a chooser whose single context parameter is ContextClass, returning objects. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static UChooserTable* CreateChooserTable(const FString& PackagePath, const FString& AssetName, UClass* ContextClass);

	/** Creates (or empties) a chooser whose single context parameter is ContextStruct, returning objects. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static UChooserTable* CreateChooserTableWithStruct(const FString& PackagePath, const FString& AssetName, UScriptStruct* ContextStruct);

	/** Adds a float-range column bound to a float/double property of the context class. Returns its index. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static int32 AddFloatRangeColumn(UChooserTable* Chooser, FName PropertyName);

	/** Adds a bool column bound to a bool property of the context class. Returns its index. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static int32 AddBoolColumn(UChooserTable* Chooser, FName PropertyName);

	/** Adds an enum column bound to an enum property of the context class. Returns its index. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static int32 AddEnumColumn(UChooserTable* Chooser, FName PropertyName, UEnum* EnumAsset);

	/** Adds a GameplayTag column bound to an FGameplayTagContainer property of the context class. Returns its index. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static int32 AddGameplayTagColumn(UChooserTable* Chooser, FName PropertyName);

	/** Adds a row returning Result (FAssetChooser, or FNestedChooser/FEvaluateChooser if Result is a UChooserTable). */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static int32 AddChooserRow(UChooserTable* Chooser, UObject* Result, const TArray<FString>& Cells);

	/** Compiles all column bindings (including MultiEnum, Output*, Name, Object, and generic InputValue bindings). */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static TArray<FString> CompileChooser(UChooserTable* Chooser);

	/** Reflection dump of a ChooserTable (studio.chooser-dump/1 schema), resolving UserDefinedEnum DisplayNames. */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Chooser")
	static FString DumpChooserToJson(const FString& ChooserAssetPath, bool bRecursive = true, int32 MaxRows = 500);

	/**
	 * Dry-run evaluation of a ChooserTable against a JSON object of context property values.
	 * Propagates OutputColumn values into nested choosers, handles empty nested tables & FallbackResult accurately,
	 * flags runtime-only columns (e.g. PoseSearchColumn / RandomizeColumn) under unevaluated_filter_columns,
	 * and supports optional first-match-only termination for single-asset Choosers.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Chooser")
	static FString EvaluateChooserToJson(
		const FString& ChooserAssetPath,
		const FString& ContextValuesJson,
		bool bEvaluateNested = true,
		bool bStopOnFirstMatch = false);
};
