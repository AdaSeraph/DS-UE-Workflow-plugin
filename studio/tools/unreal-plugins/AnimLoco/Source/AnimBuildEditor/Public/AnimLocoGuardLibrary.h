// Server-side write guard for AnimLoco MCP Toolsets: enforces allowed package roots (both upfront
// and across transacted UObjects), wraps write operations in an editor UTransBuffer transaction,
// audits dirty & transacted packages, and purges ghost UPackages created during dry_run rollbacks.
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "AnimLocoGuardLibrary.generated.h"

UCLASS()
class ANIMBUILDEDITOR_API UAnimLocoGuardLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	 * Snapshots existing and dirty content packages, validates optional TargetPath upfront,
	 * and opens an editor undo transaction for a guarded write tool call.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Guard")
	static FString BeginGuardedWrite(
		const FString& ToolName,
		const TArray<FString>& AllowedRoots,
		bool bDryRun = true,
		const FString& TargetPath = TEXT(""));

	/**
	 * Audits packages transacted, dirtied, or created since BeginGuardedWrite.
	 * If bDryRun was true, bForceRollback is true, TargetPath violated AllowedRoots, or any transacted/dirtied
	 * package lies outside AllowedRoots, cancels the transaction using the exact ActiveCount index, restores
	 * dirty flags, and purges newly created in-memory packages so subsequent commits never collide.
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Guard")
	static FString EndGuardedWrite(bool bForceRollback = false);

	/** Returns all currently dirty content package names (e.g. "/Game/..."). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Guard")
	static TArray<FString> GetDirtyPackages();

	/** Returns true if PackagePath starts with any prefix in AllowedRoots (default "/Game/_AnimBuild/"). */
	UFUNCTION(BlueprintPure, Category = "AnimLoco|Guard")
	static bool IsPackagePathAllowed(const FString& PackagePath, const TArray<FString>& AllowedRoots);

	/** Marks Object RF_Transactional and calls Modify() so UTransBuffer snapshots pre-mutation bytes (even on CDO default subobjects). */
	UFUNCTION(BlueprintCallable, Category = "AnimLoco|Guard")
	static void PrepareObjectForTransaction(UObject* Object);
};
