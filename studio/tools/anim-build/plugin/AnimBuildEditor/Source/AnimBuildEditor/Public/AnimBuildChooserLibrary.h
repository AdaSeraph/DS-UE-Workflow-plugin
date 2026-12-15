// Build Chooser tables from Python: their context, columns, rows and results are FInstancedStruct arrays that
// UE 5.8 does not expose to scripting.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimBuildChooserLibrary.generated.h"

class UChooserTable;

UCLASS()
class ANIMBUILDEDITOR_API UAnimBuildChooserLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Creates (or empties) a chooser whose single context parameter is ContextClass, returning objects. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static UChooserTable* CreateChooserTable(const FString& PackagePath, const FString& AssetName, UClass* ContextClass);

	/** Adds a float-range column bound to a float/double property of the context class. Returns its index. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static int32 AddFloatRangeColumn(UChooserTable* Chooser, FName PropertyName);

	/** Adds a bool column bound to a bool property of the context class. Returns its index. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static int32 AddBoolColumn(UChooserTable* Chooser, FName PropertyName);

	/**
	 * Adds a row returning Result. One cell per column, in column order: float range "min,max" ("*" = no bound),
	 * bool "true" / "false" / "any". Returns the row index, or -1 if the cells do not fit the columns.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static int32 AddChooserRow(UChooserTable* Chooser, UObject* Result, const TArray<FString>& Cells);

	/** Compiles the bindings; returns one line per column with its binding and any compile message. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Chooser")
	static TArray<FString> CompileChooser(UChooserTable* Chooser);
};
