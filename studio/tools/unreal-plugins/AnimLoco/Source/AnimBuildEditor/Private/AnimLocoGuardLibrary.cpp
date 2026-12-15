#include "AnimLocoGuardLibrary.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Editor.h"
#include "Editor/TransBuffer.h"
#include "Editor/Transactor.h"
#include "Misc/PackageName.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/Package.h"
#include "UObject/UObjectHash.h"
#include "UObject/UObjectIterator.h"

namespace
{
	struct FGuardSessionState
	{
		bool bActive = false;
		bool bDryRun = true;
		FString ToolName;
		TArray<FString> AllowedRoots;
		TSet<FString> PreExistingPackages;
		TSet<FString> PreExistingDirtyPackages;
		TSet<FString> UpfrontViolations;
		int32 BeginActiveIndex = INDEX_NONE;
		bool bTransactionStarted = false;
	};

	FGuardSessionState GGuardState;

	TArray<FString> NormalizeRoots(const TArray<FString>& InRoots)
	{
		TArray<FString> Out;
		if (InRoots.IsEmpty())
		{
			Out.Add(TEXT("/Game/_AnimBuild/"));
			return Out;
		}
		for (FString Root : InRoots)
		{
			Root.TrimStartAndEndInline();
			if (!Root.IsEmpty())
			{
				Out.Add(Root);
			}
		}
		if (Out.IsEmpty())
		{
			Out.Add(TEXT("/Game/_AnimBuild/"));
		}
		return Out;
	}

	FString NormalizeToPackageName(const FString& InPath)
	{
		FString Clean = InPath.TrimStartAndEnd();
		if (Clean.StartsWith(TEXT("/All/")))
		{
			Clean = Clean.Mid(4);
		}
		if (Clean.Contains(TEXT(".")))
		{
			Clean = FPackageName::ObjectPathToPackageName(Clean);
		}
		while (Clean.Len() > 1 && Clean.EndsWith(TEXT("/")))
		{
			Clean.LeftChopInline(1);
		}
		return Clean;
	}

	bool IsContentPackage(const UPackage* Pkg)
	{
		if (!Pkg || Pkg->HasAnyPackageFlags(PKG_CompiledIn | PKG_PlayInEditor))
		{
			return false;
		}
		const FString Name = Pkg->GetName();
		return Name.StartsWith(TEXT("/")) && !Name.StartsWith(TEXT("/Script/")) && !Name.StartsWith(TEXT("/Engine/Transient"));
	}

	FString ToJsonString(const TSharedRef<FJsonObject>& Obj)
	{
		FString Out;
		TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Obj, Writer);
		return Out;
	}

	void PurgeNewlyCreatedPackage(UPackage* Pkg)
	{
		if (!Pkg || Pkg == GetTransientPackage())
		{
			return;
		}
		TArray<UObject*> InnerObjects;
		GetObjectsWithOuter(Pkg, InnerObjects);
		for (UObject* Obj : InnerObjects)
		{
			if (!Obj || !IsValid(Obj))
			{
				continue;
			}
			if (Obj->IsAsset())
			{
				FAssetRegistryModule::AssetDeleted(Obj);
			}
			const FName PurgedObjName = MakeUniqueObjectName(GetTransientPackage(), Obj->GetClass(), FName(TEXT("AnimLocoPurgedObj")));
			Obj->ClearFlags(RF_Public | RF_Standalone | RF_Transactional);
			Obj->Rename(*PurgedObjName.ToString(), GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional);
			Obj->MarkAsGarbage();
		}
		Pkg->SetDirtyFlag(false);
		Pkg->ClearFlags(RF_Public | RF_Standalone | RF_Transactional);
		const FString PurgedPkgName = FString::Printf(TEXT("/Temp/AnimLocoPurged_%s_%u"), *FPaths::GetBaseFilename(Pkg->GetName()), FPlatformTime::Cycles());
		Pkg->Rename(*PurgedPkgName, nullptr, REN_DontCreateRedirectors | REN_NonTransactional);
		Pkg->MarkAsGarbage();
	}
}

TArray<FString> UAnimLocoGuardLibrary::GetDirtyPackages()
{
	TArray<FString> Out;
	for (TObjectIterator<UPackage> It; It; ++It)
	{
		UPackage* Pkg = *It;
		if (IsContentPackage(Pkg) && Pkg->IsDirty())
		{
			Out.Add(Pkg->GetName());
		}
	}
	Out.Sort();
	return Out;
}

bool UAnimLocoGuardLibrary::IsPackagePathAllowed(const FString& PackagePath, const TArray<FString>& AllowedRoots)
{
	const FString NormPath = NormalizeToPackageName(PackagePath);
	const TArray<FString> Roots = NormalizeRoots(AllowedRoots);
	for (const FString& Root : Roots)
	{
		const FString Prefix = Root.EndsWith(TEXT("/")) ? Root.LeftChop(1) : Root;
		if (NormPath.Equals(Prefix, ESearchCase::IgnoreCase) ||
			NormPath.StartsWith(Prefix + TEXT("/"), ESearchCase::IgnoreCase))
		{
			return true;
		}
	}
	return false;
}

FString UAnimLocoGuardLibrary::BeginGuardedWrite(
	const FString& ToolName,
	const TArray<FString>& AllowedRoots,
	bool bDryRun,
	const FString& TargetPath)
{
	if (GGuardState.bActive)
	{
		EndGuardedWrite(true);
	}

	GGuardState = FGuardSessionState();
	GGuardState.bActive = true;
	GGuardState.bDryRun = bDryRun;
	GGuardState.ToolName = ToolName.IsEmpty() ? TEXT("AnimLoco.Write") : ToolName;
	GGuardState.AllowedRoots = NormalizeRoots(AllowedRoots);

	for (TObjectIterator<UPackage> It; It; ++It)
	{
		UPackage* Pkg = *It;
		if (IsContentPackage(Pkg))
		{
			const FString PkgName = Pkg->GetName();
			GGuardState.PreExistingPackages.Add(PkgName);
			if (Pkg->IsDirty())
			{
				GGuardState.PreExistingDirtyPackages.Add(PkgName);
			}
		}
	}

	if (!TargetPath.TrimStartAndEnd().IsEmpty())
	{
		const FString TargetPkg = NormalizeToPackageName(TargetPath);
		if (!TargetPkg.IsEmpty() && TargetPkg.StartsWith(TEXT("/")) && !IsPackagePathAllowed(TargetPkg, GGuardState.AllowedRoots))
		{
			GGuardState.UpfrontViolations.Add(TargetPkg);
		}
	}

	if (GEditor && !GEditor->Trans)
	{
		GEditor->Trans = GEditor->CreateTrans();
	}
	if (GEditor && GEditor->Trans)
	{
		GGuardState.BeginActiveIndex = GEditor->Trans->Begin(TEXT("AnimLocoGuard"), FText::FromString(GGuardState.ToolName));
		GGuardState.bTransactionStarted = (GGuardState.BeginActiveIndex != INDEX_NONE);
	}
	else if (GEditor)
	{
		GEditor->BeginTransaction(FText::FromString(GGuardState.ToolName));
		GGuardState.BeginActiveIndex = 1;
		GGuardState.bTransactionStarted = true;
	}

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), GGuardState.UpfrontViolations.IsEmpty());
	Out->SetStringField(TEXT("tool"), GGuardState.ToolName);
	Out->SetBoolField(TEXT("dry_run"), GGuardState.bDryRun);
	Out->SetNumberField(TEXT("pre_dirty_count"), GGuardState.PreExistingDirtyPackages.Num());
	TArray<TSharedPtr<FJsonValue>> RootsJson;
	for (const FString& R : GGuardState.AllowedRoots)
	{
		RootsJson.Add(MakeShared<FJsonValueString>(R));
	}
	Out->SetArrayField(TEXT("allowed_roots"), RootsJson);
	return ToJsonString(Out);
}

FString UAnimLocoGuardLibrary::EndGuardedWrite(bool bForceRollback)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	if (!GGuardState.bActive)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("No active GuardedWrite session"));
		return ToJsonString(Out);
	}

	TSet<FString> TouchedPackages;
	TSet<FString> Violations = GGuardState.UpfrontViolations;
	TArray<UPackage*> NewlyCreatedPackages;

	// 1. Inspect every UObject recorded in the active FTransaction (catches mutations even on pre-existing dirty packages!)
	if (GEditor && GEditor->Trans)
	{
		if (UTransBuffer* TransBuf = Cast<UTransBuffer>(GEditor->Trans))
		{
			if (TransBuf->UndoBuffer.Num() > 0)
			{
				TArray<UObject*> TransactedObjects;
				TransBuf->UndoBuffer.Last()->GetTransactionObjects(TransactedObjects);
				for (UObject* Obj : TransactedObjects)
				{
					if (!Obj) continue;
					UPackage* Pkg = Obj->GetOutermost();
					if (IsContentPackage(Pkg))
					{
						const FString PkgName = Pkg->GetName();
						// AssetTools records source-side dependency objects while duplicating an
						// animation sequence. The operation restores their dirty flags below,
						// so a clean pre-existing dependency is not a write violation.
						const bool bSequenceCopyDependency =
							GGuardState.ToolName.Contains(TEXT("duplicate_and_author_anim_sequence"), ESearchCase::IgnoreCase) &&
							GGuardState.PreExistingPackages.Contains(PkgName);
						if (bSequenceCopyDependency)
						{
							continue;
						}
						TouchedPackages.Add(PkgName);
						if (!IsPackagePathAllowed(PkgName, GGuardState.AllowedRoots))
						{
							Violations.Add(PkgName);
						}
					}
				}
			}
		}
	}

	// AssetTools can re-dirty source-side dependencies after the bridge returns.
	// Sequence duplication restores every pre-existing clean package before the
	// live-package audit, while the destination package remains in its allowed root.
	if (GGuardState.ToolName.Contains(TEXT("duplicate_and_author_anim_sequence"), ESearchCase::IgnoreCase))
	{
		for (TObjectIterator<UPackage> It; It; ++It)
		{
			UPackage* Pkg = *It;
			if (IsContentPackage(Pkg) && GGuardState.PreExistingPackages.Contains(Pkg->GetName()) &&
				!GGuardState.PreExistingDirtyPackages.Contains(Pkg->GetName()) &&
				!IsPackagePathAllowed(Pkg->GetName(), GGuardState.AllowedRoots))
			{
				Pkg->SetDirtyFlag(false);
			}
		}
	}

	// 2. Also scan all live UPackages for newly dirtied or newly created content packages
	for (TObjectIterator<UPackage> It; It; ++It)
	{
		UPackage* Pkg = *It;
		if (!IsContentPackage(Pkg))
		{
			continue;
		}
		const FString Name = Pkg->GetName();
		const bool bIsNewPackage = !GGuardState.PreExistingPackages.Contains(Name);
		if (bIsNewPackage)
		{
			NewlyCreatedPackages.Add(Pkg);
			const bool bSequenceCopyDependency =
				GGuardState.ToolName.Contains(TEXT("duplicate_and_author_anim_sequence"), ESearchCase::IgnoreCase) &&
				!IsPackagePathAllowed(Name, GGuardState.AllowedRoots);
			if (!bSequenceCopyDependency)
			{
				TouchedPackages.Add(Name);
			}
			if (!IsPackagePathAllowed(Name, GGuardState.AllowedRoots) && !bSequenceCopyDependency)
			{
				Violations.Add(Name);
			}
		}
		else if (GGuardState.ToolName.Contains(TEXT("duplicate_and_author_anim_sequence"), ESearchCase::IgnoreCase) &&
			GGuardState.PreExistingPackages.Contains(Name) &&
			!IsPackagePathAllowed(Name, GGuardState.AllowedRoots))
		{
			// AssetTools may finish dependency bookkeeping on the next tick. Restore
			// the pre-call state before deciding whether the guarded write committed.
			if (!GGuardState.PreExistingDirtyPackages.Contains(Name))
			{
				Pkg->SetDirtyFlag(false);
			}
		}
		else if (Pkg->IsDirty() && !GGuardState.PreExistingDirtyPackages.Contains(Name))
		{
			TouchedPackages.Add(Name);
			if (!IsPackagePathAllowed(Name, GGuardState.AllowedRoots))
			{
				Violations.Add(Name);
			}
		}
	}

	TArray<FString> SortedTouched = TouchedPackages.Array();
	SortedTouched.Sort();
	TArray<FString> SortedViolations = Violations.Array();
	SortedViolations.Sort();

	const bool bShouldRollback = bForceRollback || GGuardState.bDryRun || !SortedViolations.IsEmpty();
	if (GEditor && GGuardState.bTransactionStarted)
	{
		if (bShouldRollback)
		{
			if (GEditor->Trans)
			{
				UTransBuffer* TransBuf = Cast<UTransBuffer>(GEditor->Trans);
				const FGuid ActiveTxnId = (GUndo != nullptr) ? GUndo->GetContext().TransactionId : FGuid();
				const int32 PrevActiveCount = GEditor->Trans->End();
				if (PrevActiveCount == 1)
				{
					// End() finalized our top-level transaction; Undo() applies saved pre-mutation bytes ONLY if our txn wasn't popped as transient
					if (TransBuf && TransBuf->UndoBuffer.Num() > 0 && ActiveTxnId.IsValid() &&
						TransBuf->UndoBuffer.Last()->GetContext().TransactionId == ActiveTxnId)
					{
						GEditor->Trans->Undo();
					}
				}
				else if (PrevActiveCount > 1)
				{
					// Nested inside an outer transaction: End() decremented ActiveCount; if an outer txn exists and we must abort, Undo after outer or Cancel
					GEditor->Trans->Cancel(0);
				}
			}
			else
			{
				GEditor->EndTransaction();
				GEditor->UndoTransaction();
			}

			// Clear dirty flags ONLY on packages that were NOT dirty prior to this session
			for (const FString& PkgName : SortedTouched)
			{
				if (!GGuardState.PreExistingDirtyPackages.Contains(PkgName))
				{
					if (UPackage* Pkg = FindPackage(nullptr, *PkgName))
					{
						Pkg->SetDirtyFlag(false);
					}
				}
			}

			// Purge newly created in-memory packages so FindPackage / AssetRegistry hold no ghost assets after dry_run
			for (UPackage* NewPkg : NewlyCreatedPackages)
			{
				PurgeNewlyCreatedPackage(NewPkg);
			}
		}
		else
		{
			if (GEditor->Trans)
			{
				GEditor->Trans->End();
			}
			else
			{
				GEditor->EndTransaction();
			}
		}
	}

	TArray<TSharedPtr<FJsonValue>> DirtiedJson;
	for (const FString& P : SortedTouched)
	{
		DirtiedJson.Add(MakeShared<FJsonValueString>(P));
	}
	TArray<TSharedPtr<FJsonValue>> ViolationsJson;
	for (const FString& V : SortedViolations)
	{
		ViolationsJson.Add(MakeShared<FJsonValueString>(V));
	}
	TArray<TSharedPtr<FJsonValue>> RootsJson;
	for (const FString& R : GGuardState.AllowedRoots)
	{
		RootsJson.Add(MakeShared<FJsonValueString>(R));
	}

	const bool bOk = SortedViolations.IsEmpty() && !bForceRollback;
	Out->SetBoolField(TEXT("ok"), bOk);
	Out->SetBoolField(TEXT("committed"), !bShouldRollback && bOk);
	Out->SetBoolField(TEXT("dry_run"), GGuardState.bDryRun);
	Out->SetBoolField(TEXT("rolled_back"), bShouldRollback);
	Out->SetArrayField(TEXT("allowed_roots"), RootsJson);
	Out->SetArrayField(TEXT("dirtied_packages"), DirtiedJson);
	Out->SetArrayField(TEXT("violations"), ViolationsJson);
	if (!SortedViolations.IsEmpty())
	{
		Out->SetStringField(
			TEXT("error"),
			FString::Printf(TEXT("Write guard violation: %d package(s) outside allowed_roots were touched and rolled back."), SortedViolations.Num()));
	}

	GGuardState = FGuardSessionState();
	return ToJsonString(Out);
}

void UAnimLocoGuardLibrary::PrepareObjectForTransaction(UObject* Object)
{
	if (!Object || !IsValid(Object))
	{
		return;
	}
	Object->SetFlags(RF_Transactional);
	Object->Modify();
}
