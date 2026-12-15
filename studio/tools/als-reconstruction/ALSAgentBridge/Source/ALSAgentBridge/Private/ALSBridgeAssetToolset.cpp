#include "ALSBridgeAssetToolset.h"
#include "AssetCompilingManager.h"
#include "Engine/Blueprint.h"
#include "Misc/FileHelper.h"
#include "RigVMCore/RigVM.h"
#include "RigVMHost.h"

#include "ALSBridgeAssetBuilder.h"
#include "ALSBridgeBuilder.h"
#include "Animation/AnimSequenceBase.h"
#include "Animation/Skeleton.h"
#include "ALSBridgeLevels.h"
#include "ALSBridgeUtils.h"
#include "Engine/World.h"
#include "Editor.h"
#include "EngineUtils.h"
#include "Landscape.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetRegistry/IAssetRegistry.h"
#include "Animation/AnimBlueprint.h"
#include "Components/ActorComponent.h"
#include "FileHelpers.h"
#include "HAL/FileManager.h"
#include "Misc/Paths.h"
#include "UObject/LinkerLoad.h"
#include "Misc/PackageName.h"
#include "Misc/EngineVersion.h"
#include "Modules/ModuleManager.h"
#include "ObjectTools.h"
#include "PackageTools.h"
#include "Containers/Ticker.h"
#include "Misc/CoreDelegates.h"
#include "UObject/UObjectIterator.h"
#include "UObject/Package.h"

using namespace UE::ALSBridge;

namespace
{
	UPackage* ResolvePackage(FALSBridgeResult& Result, const FString& Path, bool bLoad)
	{
		const FString PackageName = PackageOf(Path);
		UPackage* Package = FindPackage(nullptr, *PackageName);
		if (!Package && bLoad && FPackageName::DoesPackageExist(PackageName))
		{
			Package = LoadPackage(nullptr, *PackageName, LOAD_None);
		}
		if (!Package)
		{
			AddFail(Result, FString::Printf(TEXT("Package %s not found."), *PackageName));
		}
		return Package;
	}

	bool IsDeletable(const FString& PackageName)
	{
		return PackageName.StartsWith(TEXT("/Game/ALSR/")) || PackageName.StartsWith(TEXT("/Game/ALSR_Probe/"));
	}
}

FALSBridgeResult UALSBridgeAssetToolset::CreateAnimBlueprint(const FString& PackagePath, const FString& ParentClass, const FString& TargetSkeleton, const FString& PreviewMesh)
{
	FALSBridgeResult Result;
	TSharedRef<FJsonObject> Recipe = MakeShared<FJsonObject>();
	TSharedRef<FJsonObject> Asset = MakeShared<FJsonObject>();
	Asset->SetStringField(TEXT("path"), PackagePath);
	Asset->SetStringField(TEXT("class"), UAnimBlueprint::StaticClass()->GetPathName());
	Recipe->SetObjectField(TEXT("asset"), Asset);
	TSharedRef<FJsonObject> Create = MakeShared<FJsonObject>();
	Create->SetStringField(TEXT("parent_class"), ParentClass);
	Create->SetStringField(TEXT("target_skeleton"), TargetSkeleton.IsEmpty() ? TEXT("None") : TargetSkeleton);
	Create->SetStringField(TEXT("preview_mesh"), PreviewMesh.IsEmpty() ? TEXT("None") : PreviewMesh);
	Recipe->SetObjectField(TEXT("create"), Create);

	TSharedRef<FJsonObject> Report = MakeShared<FJsonObject>();
	if (UAnimBlueprint* AnimBlueprint = Cast<UAnimBlueprint>(Build::BuildBlueprint(Result, Recipe, Report)))
	{
		Report->SetStringField(TEXT("target_skeleton"), GetPathNameSafe(AnimBlueprint->TargetSkeleton));
		Report->SetStringField(TEXT("parent_class"), GetPathNameSafe(AnimBlueprint->ParentClass));
		if (!AnimBlueprint->TargetSkeleton && !TargetSkeleton.IsEmpty())
		{
			AddFail(Result, TEXT("Read-back: TargetSkeleton is empty after creation."));
		}
	}
	SetData(Result, Report);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::SaveAssets(const TArray<FString>& AssetPaths)
{
	FALSBridgeResult Result;
	TArray<UPackage*> Packages;
	for (const FString& Path : AssetPaths)
	{
		if (UPackage* Package = ResolvePackage(Result, Path, false))
		{
			Packages.AddUnique(Package);
			// A level saves with the packages of its external actors and folders.
			if (UWorld* World = UWorld::FindWorldInPackage(Package))
			{
				for (UPackage* External : Levels::PackagesToSave(World))
				{
					Packages.AddUnique(External);
				}
			}
		}
	}
	// Save from a settled state: every asynchronous build (animation compression, mesh and texture builds) finished
	// before the packages are written (H attempt-2: a save forced compression builds that were still running).
	FAssetCompilingManager::Get().FinishAllCompilation();
	if (Packages.Num() && !UEditorLoadingAndSavingUtils::SavePackages(Packages, /*bOnlyDirty*/ false))
	{
		AddFail(Result, TEXT("SavePackages reported a failure."));
	}
	TSharedRef<FJsonObject> Files = MakeShared<FJsonObject>();
	for (const UPackage* Package : Packages)
	{
		const FString File = FPackageName::LongPackageNameToFilename(Package->GetName(),
			Package->ContainsMap() ? FPackageName::GetMapPackageExtension() : FPackageName::GetAssetPackageExtension());
		const int64 Size = IFileManager::Get().FileSize(*File);
		if (Size <= 0)
		{
			AddFail(Result, FString::Printf(TEXT("%s: no file on disk after save (%s)."), *Package->GetName(), *File));
		}
		if (Package->IsDirty())
		{
			AddFail(Result, FString::Printf(TEXT("%s is still dirty after save."), *Package->GetName()));
		}
		Files->SetNumberField(FPaths::ConvertRelativePathToFull(File), static_cast<double>(Size));
	}
	SetData(Result, Files);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::ReloadAssets(const TArray<FString>& AssetPaths)
{
	FALSBridgeResult Result;
	TArray<UPackage*> Packages;
	TArray<FString> LevelPackages;
	for (const FString& Path : AssetPaths)
	{
		// A level is recognised from its file and is not loaded here: loading it as a plain asset first kept the package
		// in memory through the unload, so LoadMap reused it instead of reading the file (reported NOT_ASSESSED).
		FString MapFile;
		const FString MapPackage = PackageOf(Path);
		if (!FindPackage(nullptr, *MapPackage) && FPackageName::DoesPackageExist(MapPackage, &MapFile)
			&& FPaths::GetExtension(MapFile, true) == FPackageName::GetMapPackageExtension())
		{
			LevelPackages.Add(MapPackage);
			continue;
		}
		if (UPackage* Package = ResolvePackage(Result, Path, true))
		{
			if (UWorld* World = UWorld::FindWorldInPackage(Package))
			{
				for (const UPackage* Part : Levels::PackagesToSave(World))
				{
					if (Part->IsDirty())
					{
						AddFail(Result, FString::Printf(TEXT("%s has unsaved changes; save it before reloading."), *Part->GetName()));
					}
				}
				LevelPackages.Add(Package->GetName());
				continue;
			}
			if (Package->IsDirty())
			{
				AddFail(Result, FString::Printf(TEXT("%s has unsaved changes; save it before reloading."), *Package->GetName()));
				continue;
			}
			Packages.AddUnique(Package);
		}
	}
	if (Result.Status == TEXT("FAIL"))
	{
		return Result;
	}
	FText Error;
	if (Packages.Num())
	{
		// Live instances in an open level would be torn down under their reloaded classes.
		const FString Left = Levels::LeaveSavedEditorWorld();
		if (!Left.IsEmpty())
		{
			UE_LOG(LogTemp, Display, TEXT("ALSAgentBridge: left %s (blank map) before reloading assets."), *Left);
		}
		UPackageTools::ReloadPackages(Packages, Error, EReloadPackagesInteractionMode::AssumePositive);
	}
	if (!Error.IsEmpty())
	{
		AddFail(Result, TEXT("ReloadPackages: ") + Error.ToString());
	}
	for (const FString& Level : LevelPackages)
	{
		Levels::ReloadLevel(Result, Level);
	}
	TSharedRef<FJsonObject> Reloaded = MakeShared<FJsonObject>();
	for (const FString& Path : AssetPaths)
	{
		const UObject* Asset = LoadAssetByPath(Path);
		Reloaded->SetStringField(Path, Asset ? Asset->GetClass()->GetName() : TEXT("<not loadable>"));
		if (!Asset)
		{
			AddFail(Result, FString::Printf(TEXT("%s is not loadable after reload."), *Path));
		}
	}
	SetData(Result, Reloaded);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::DiscardAndReloadAssets(const TArray<FString>& AssetPaths)
{
	FALSBridgeResult Result;
	TArray<UPackage*> Packages;
	TArray<TSharedPtr<FJsonValue>> Discarded;
	for (const FString& Path : AssetPaths)
	{
		if (!PackageOf(Path).StartsWith(TEXT("/Game/ALSR/")))
		{
			AddFail(Result, Path + TEXT(": only pipeline targets under /Game/ALSR are discarded and reloaded."));
			continue;
		}
		if (UPackage* Package = ResolvePackage(Result, Path, true))
		{
			if (UWorld::FindWorldInPackage(Package))
			{
				AddFail(Result, Path + TEXT(": a level is not discarded and reloaded."));
				continue;
			}
			if (Package->IsDirty())
			{
				Discarded.Add(MakeShared<FJsonValueString>(Package->GetName()));
				Package->SetDirtyFlag(false);
			}
			Packages.AddUnique(Package);
		}
	}
	if (Result.Status == TEXT("FAIL"))
	{
		return Result;
	}
	FText Error;
	if (Packages.Num())
	{
		const FString Left = Levels::LeaveSavedEditorWorld();
		if (!Left.IsEmpty())
		{
			UE_LOG(LogTemp, Display, TEXT("ALSAgentBridge: left %s (blank map) before reloading assets."), *Left);
		}
		UPackageTools::ReloadPackages(Packages, Error, EReloadPackagesInteractionMode::AssumePositive);
	}
	if (!Error.IsEmpty())
	{
		AddFail(Result, TEXT("ReloadPackages: ") + Error.ToString());
	}
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetArrayField(TEXT("discarded_dirty_packages"), Discarded);
	for (const FString& Path : AssetPaths)
	{
		const UObject* Asset = LoadAssetByPath(Path);
		const UPackage* Package = Asset ? Asset->GetPackage() : nullptr;
		Data->SetStringField(Path, Asset ? Asset->GetClass()->GetName() : TEXT("<not loadable>"));
		if (!Asset)
		{
			AddFail(Result, FString::Printf(TEXT("%s is not loadable after reload."), *Path));
		}
		else if (Package && Package->IsDirty())
		{
			AddFail(Result, FString::Printf(TEXT("%s is dirty again after reload."), *Path));
		}
	}
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::DeleteAssets(const TArray<FString>& AssetPaths)
{
	FALSBridgeResult Result;
	TArray<UObject*> Objects;
	TArray<FString> LevelDirectories;
	for (const FString& Path : AssetPaths)
	{
		const FString PackageName = PackageOf(Path);
		if (!IsDeletable(PackageName))
		{
			AddFail(Result, FString::Printf(TEXT("%s is outside /Game/ALSR and /Game/ALSR_Probe; refused."), *PackageName));
			continue;
		}
		FString MapFile;
		if (FPackageName::DoesPackageExist(PackageName, &MapFile) && FPaths::GetExtension(MapFile, true) == FPackageName::GetMapPackageExtension())
		{
			// A level: unload it if it is open, then its file and its external actor/object directories go.
			LevelDirectories.Append(Levels::PrepareLevelDelete(PackageName));
			continue;
		}
		if (UObject* Asset = LoadAssetByPath(PackageName))
		{
			Objects.Add(Asset);
		}
		else
		{
			AddNotAssessed(Result, FString::Printf(TEXT("%s does not exist; nothing to delete."), *PackageName));
		}
	}
	// A Blueprint class that another class's defaults use as a component (a component class override: B_Als_Character's
	// Camera is a B_Als_CameraComponent) cannot be force-deleted: UE destroys that template component, which was never
	// registered with its attach parent, and asserts (SceneComponent.cpp DestroyComponent). The owners are named instead;
	// the caller deletes them first. Garbage from earlier compiles (REINST_/TRASH classes) is collected first so that
	// only live owners are named.
	TArray<TSharedPtr<FJsonValue>> BlockedBy;
	TArray<TSharedPtr<FJsonValue>> BlockingComponents;
	if (Objects.ContainsByPredicate([](const UObject* Object) { return Object->IsA<UBlueprint>(); }))
	{
		CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
	}
	for (const UObject* Object : Objects)
	{
		const UBlueprint* Blueprint = Cast<UBlueprint>(Object);
		UObject* CDO = Blueprint && Blueprint->GeneratedClass ? Blueprint->GeneratedClass->GetDefaultObject(false) : nullptr;
		if (!CDO)
		{
			continue;
		}
		TArray<UObject*> Instances;
		CDO->GetArchetypeInstances(Instances);
		for (const UObject* Instance : Instances)
		{
			const UObject* Owner = Instance->GetOuter();
			if (Instance->IsA<UActorComponent>() && Owner && Owner->HasAnyFlags(RF_ClassDefaultObject))
			{
				const UObject* OwnerBlueprint = Owner->GetClass()->ClassGeneratedBy;
				const FString Name = OwnerBlueprint ? OwnerBlueprint->GetOutermost()->GetName() : Owner->GetClass()->GetPathName();
				BlockingComponents.Add(MakeShared<FJsonValueString>(Instance->GetPathName()));
				if (!BlockedBy.ContainsByPredicate([&Name](const TSharedPtr<FJsonValue>& V) { return V->AsString() == Name; }))
				{
					BlockedBy.Add(MakeShared<FJsonValueString>(Name));
				}
			}
		}
	}
	if (BlockedBy.Num())
	{
		TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
		Data->SetArrayField(TEXT("blocked_by"), BlockedBy);
		Data->SetArrayField(TEXT("blocking_components"), BlockingComponents);
		SetData(Result, Data);
		AddFail(Result, TEXT("Other classes use these Blueprint classes as default components; delete them first (see blocked_by)."));
		return Result;
	}
	const int32 Requested = Objects.Num();
	if (Requested)
	{
		// Live instances in an open level would be destroyed with their classes.
		const FString Left = Levels::LeaveSavedEditorWorld();
		if (!Left.IsEmpty())
		{
			UE_LOG(LogTemp, Display, TEXT("ALSAgentBridge: left %s (blank map) before deleting assets."), *Left);
		}
	}
	const int32 Deleted = Requested ? ObjectTools::ForceDeleteObjects(Objects, /*ShowConfirmation*/ false) : 0;
	Objects.Reset();
	CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
	if (Deleted != Requested)
	{
		AddFail(Result, FString::Printf(TEXT("Deleted %d of %d assets."), Deleted, Requested));
	}
	// ForceDeleteObjects does not always remove the package file (observed on 5.8.3 with -unattended); finish the job.
	IAssetRegistry& Registry = FModuleManager::LoadModuleChecked<FAssetRegistryModule>("AssetRegistry").Get();
	TArray<FString> RemovedFiles;
	for (const FString& Path : AssetPaths)
	{
		const FString PackageName = PackageOf(Path);
		FString Filename;
		if (!IsDeletable(PackageName) || !FPackageName::DoesPackageExist(PackageName, &Filename))
		{
			continue;
		}
		if (UPackage* Package = FindPackage(nullptr, *PackageName))
		{
			ResetLoaders(Package);
		}
		Filename = FPaths::ConvertRelativePathToFull(Filename);
		if (IFileManager::Get().Delete(*Filename, /*RequireExists*/ false, /*EvenReadOnly*/ true, /*Quiet*/ true))
		{
			RemovedFiles.Add(Filename);
		}
		// The file itself: FPackageName::DoesPackageExist can still answer true for a level just deleted from disk
		// (observed for both levels on 5.8.3 after their files were removed), which reported a false failure.
		if (IFileManager::Get().FileExists(*Filename))
		{
			AddFail(Result, FString::Printf(TEXT("%s still exists on disk after delete."), *PackageName));
		}
	}
	for (const FString& Directory : LevelDirectories)
	{
		if (IFileManager::Get().DirectoryExists(*Directory))
		{
			TArray<FString> Files;
			IFileManager::Get().FindFilesRecursive(Files, *Directory, TEXT("*.uasset"), /*Files*/ true, /*Directories*/ false);
			for (const FString& File : Files)
			{
				FString LongName;
				if (FPackageName::TryConvertFilenameToLongPackageName(File, LongName))
				{
					if (UPackage* Package = FindPackage(nullptr, *LongName))
					{
						ResetLoaders(Package);
					}
				}
				RemovedFiles.Add(File);
			}
			if (!IFileManager::Get().DeleteDirectory(*Directory, /*RequireExists*/ false, /*Tree*/ true))
			{
				AddFail(Result, FString::Printf(TEXT("Could not delete %s."), *Directory));
			}
		}
	}
	if (RemovedFiles.Num())
	{
		Registry.ScanModifiedAssetFiles(RemovedFiles);
	}
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetNumberField(TEXT("deleted"), Deleted);
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::ScanDependencies(const FString& Folder, const FString& OutputFile)
{
	FALSBridgeResult Result;
	IAssetRegistry& Registry = FModuleManager::LoadModuleChecked<FAssetRegistryModule>("AssetRegistry").Get();
	Registry.ScanPathsSynchronous({Folder}, /*bForceRescan*/ true);
	TArray<FAssetData> Assets;
	Registry.GetAssetsByPath(FName(*Folder), Assets, /*bRecursive*/ true);

	TSharedRef<FJsonObject> Packages = MakeShared<FJsonObject>();
	TMap<FString, int32> Roots;
	TSet<FName> Seen;
	for (const FAssetData& Asset : Assets)
	{
		if (Seen.Contains(Asset.PackageName))
		{
			continue;
		}
		Seen.Add(Asset.PackageName);
		TArray<FAssetDependency> Dependencies;
		Registry.GetDependencies(FAssetIdentifier(Asset.PackageName), Dependencies, UE::AssetRegistry::EDependencyCategory::Package);
		TArray<TSharedPtr<FJsonValue>> List;
		for (const FAssetDependency& Dependency : Dependencies)
		{
			const FString Name = Dependency.AssetId.PackageName.ToString();
			const bool bHard = EnumHasAnyFlags(Dependency.Properties, UE::AssetRegistry::EDependencyProperty::Hard);
			List.Add(MakeShared<FJsonValueString>(FString::Printf(TEXT("%s %s"), bHard ? TEXT("hard") : TEXT("soft"), *Name)));
			FString Root = Name;
			int32 Slash = INDEX_NONE;
			if (Root.Len() > 1 && Root.RightChop(1).FindChar(TEXT('/'), Slash))
			{
				Root = Root.Left(Slash + 1);
			}
			Roots.FindOrAdd(Root)++;
		}
		Packages->SetArrayField(Asset.PackageName.ToString(), List);
	}
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetStringField(TEXT("folder"), Folder);
	Out->SetObjectField(TEXT("packages"), Packages);
	TSharedRef<FJsonObject> RootCounts = MakeShared<FJsonObject>();
	for (const TPair<FString, int32>& Pair : Roots)
	{
		RootCounts->SetNumberField(Pair.Key, Pair.Value);
	}
	Out->SetObjectField(TEXT("dependency_roots"), RootCounts);
	WriteJsonFile(Result, OutputFile, Out);
	TSharedRef<FJsonObject> Summary = MakeShared<FJsonObject>();
	Summary->SetNumberField(TEXT("packages"), Seen.Num());
	Summary->SetObjectField(TEXT("dependency_roots"), RootCounts);
	SetData(Result, Summary);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::QuitEditor(bool bDiscardUnsaved)
{
	FALSBridgeResult Result;
	TArray<FString> Dirty;
	for (TObjectIterator<UPackage> It; It; ++It)
	{
		if (It->IsDirty() && !It->HasAnyFlags(RF_Transient) && !It->HasAnyPackageFlags(PKG_CompiledIn) && !It->GetName().StartsWith(TEXT("/Temp/")) && !It->GetName().StartsWith(TEXT("/Script/")))
		{
			Dirty.Add(It->GetName());
			if (bDiscardUnsaved)
			{
				It->SetDirtyFlag(false);
			}
		}
	}
	// The full list is always reported, so the caller can inspect what would be lost before choosing to discard.
	Dirty.Sort();
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	TArray<TSharedPtr<FJsonValue>> DirtyList;
	for (const FString& Name : Dirty)
	{
		DirtyList.Add(MakeShared<FJsonValueString>(Name));
	}
	Data->SetArrayField(TEXT("dirty_packages"), DirtyList);
	if (Dirty.Num() && !bDiscardUnsaved)
	{
		SetData(Result, Data);
		AddFail(Result, FString::Printf(TEXT("%d packages have unsaved changes (e.g. %s); save them or pass bDiscardUnsaved."), Dirty.Num(), *Dirty[0]));
		return Result;
	}
	FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([](float)
	{
		RequestEngineExit(TEXT("ALSAgentBridge QuitEditor"));
		return false;
	}), 1.0f);
	Data->SetNumberField(TEXT("discarded_dirty_packages"), bDiscardUnsaved ? Dirty.Num() : 0);
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::UpdateLandscapeLayers(const FString& LevelPath)
{
	FALSBridgeResult Result;
	UWorld* World = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
	if (!World || World->GetOutermost()->GetName() != LevelPath)
	{
		AddFail(Result, FString::Printf(TEXT("%s is not the level open in the editor world (%s)."), *LevelPath,
			World ? *World->GetOutermost()->GetName() : TEXT("none")));
		return Result;
	}
	TArray<TSharedPtr<FJsonValue>> Updated;
	for (TActorIterator<ALandscape> It(World); It; ++It)
	{
		It->ForceLayersFullUpdate();
		Updated.Add(MakeShared<FJsonValueString>(It->GetName()));
	}
	TArray<UPackage*> Dirty;
	FEditorFileUtils::GetDirtyPackages(Dirty);
	TArray<TSharedPtr<FJsonValue>> DirtyNames;
	for (const UPackage* Package : Dirty)
	{
		DirtyNames.Add(MakeShared<FJsonValueString>(Package->GetName()));
	}
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetArrayField(TEXT("landscapes_updated"), Updated);
	Data->SetArrayField(TEXT("dirty_packages"), DirtyNames);
	if (Updated.Num() == 0)
	{
		AddNotAssessed(Result, LevelPath + TEXT(": no landscape in the level."));
	}
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::RetireInputCopies(const TArray<FString>& AssetPaths)
{
	FALSBridgeResult Result;
	if (!IFileManager::Get().FileExists(*FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("ALSR"), TEXT("pipeline-state.json"))))
	{
		AddFail(Result, TEXT("Not a pipeline target (no Saved/ALSR/pipeline-state.json); refused."));
		return Result;
	}
	const FString PluginContent = FPaths::ConvertRelativePathToFull(FPaths::Combine(FPaths::ProjectPluginsDir(), TEXT("ALS"), TEXT("Content"))) / TEXT("");
	TArray<UObject*> Objects;
	TArray<FString> Files;
	for (const FString& Path : AssetPaths)
	{
		const FString PackageName = PackageOf(Path);
		FString Filename;
		if (!PackageName.StartsWith(TEXT("/ALS/")) || !FPackageName::DoesPackageExist(PackageName, &Filename))
		{
			AddFail(Result, PackageName + TEXT(": not an existing /ALS/ package; refused."));
			continue;
		}
		Filename = FPaths::ConvertRelativePathToFull(Filename);
		if (!Filename.StartsWith(PluginContent) || FPaths::GetExtension(Filename, true) != FPackageName::GetAssetPackageExtension())
		{
			AddFail(Result, PackageName + TEXT(": not an asset file in this project's Plugins/ALS/Content; refused."));
			continue;
		}
		UObject* Asset = LoadAssetByPath(PackageName);
		if (!Asset || Asset->IsA<UBlueprint>())
		{
			AddFail(Result, PackageName + TEXT(": not loadable, or a Blueprint; refused."));
			continue;
		}
		Objects.Add(Asset);
		Files.Add(Filename);
	}
	if (!Result.Issues.IsEmpty())
	{
		return Result;
	}
	const int32 Requested = Objects.Num();
	const int32 Deleted = Requested ? ObjectTools::ForceDeleteObjects(Objects, /*ShowConfirmation*/ false) : 0;
	Objects.Reset();
	CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
	if (Deleted != Requested)
	{
		AddFail(Result, FString::Printf(TEXT("Deleted %d of %d assets."), Deleted, Requested));
	}
	TArray<TSharedPtr<FJsonValue>> Removed;
	for (const FString& Filename : Files)
	{
		IFileManager::Get().Delete(*Filename, /*RequireExists*/ false, /*EvenReadOnly*/ true, /*Quiet*/ true);
		if (IFileManager::Get().FileExists(*Filename))
		{
			AddFail(Result, Filename + TEXT(" still exists on disk after delete."));
		}
		else
		{
			Removed.Add(MakeShared<FJsonValueString>(Filename));
		}
	}
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetArrayField(TEXT("removed_files"), Removed);
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::GetBridgeInfo()
{
	FALSBridgeResult Result;
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	const FString Module = FPaths::ConvertRelativePathToFull(FModuleManager::Get().GetModuleFilename(TEXT("ALSAgentBridge")));
	Data->SetStringField(TEXT("module_file"), Module);
	const FFileStatData Stat = IFileManager::Get().GetStatData(*Module);
	Data->SetNumberField(TEXT("module_size"), static_cast<double>(Stat.FileSize));
	Data->SetStringField(TEXT("module_modified_utc"), Stat.ModificationTime.ToIso8601());
	Data->SetStringField(TEXT("compiled"), TEXT(__DATE__ " " __TIME__));
	Data->SetStringField(TEXT("project"), FPaths::ConvertRelativePathToFull(FPaths::GetProjectFilePath()));
	Data->SetStringField(TEXT("engine_version"), FEngineVersion::Current().ToString());
	// The local derived-data cache root this editor was started with (launch_editor.py sets UE-LocalDataCachePath). The
	// pipeline builds only in an editor whose cache is thrown away afterwards (launch_editor.py --build-cache):
	// references/deviations.md § Found and fixed: stale animation derived data.
	Data->SetStringField(TEXT("ddc_root"), FPlatformMisc::GetEnvironmentVariable(TEXT("UE-LocalDataCachePath")));
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::SanitizeInputs(const TArray<FString>& AssetPaths, const FString& ReportFile)
{
	FALSBridgeResult Result;
	TSharedRef<FJsonObject> Report = MakeShared<FJsonObject>();
	int32 Changed = 0;
	for (const FString& Path : AssetPaths)
	{
		if (PackageOf(Path).StartsWith(TEXT("/Game/ALSR")))
		{
			AddFail(Result, FString::Printf(TEXT("%s is a reconstructed asset, not an input; refused."), *Path));
			continue;
		}
		UObject* Asset = LoadAssetByPath(Path);
		TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
		if (USkeleton* Skeleton = Cast<USkeleton>(Asset))
		{
			Assets::SanitizeSkeleton(Result, Skeleton, Entry);
			++Changed;
		}
		else if (UAnimSequenceBase* Animation = Cast<UAnimSequenceBase>(Asset))
		{
			Assets::SanitizeAnimation(Result, Animation, Entry);
			++Changed;
		}
		else if (Asset)
		{
			Entry->SetStringField(TEXT("unchanged"), Asset->GetClass()->GetName());
		}
		else
		{
			AddFail(Result, FString::Printf(TEXT("%s not found."), *Path));
			continue;
		}
		Report->SetObjectField(Path, Entry);
	}
	WriteJsonFile(Result, ReportFile, Report);
	TSharedRef<FJsonObject> Summary = MakeShared<FJsonObject>();
	Summary->SetNumberField(TEXT("sanitized"), Changed);
	Summary->SetNumberField(TEXT("assets"), AssetPaths.Num());
	SetData(Result, Summary);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::ApplyProjectSettings(const FString& RecipeFile)
{
	FALSBridgeResult Result;
	const TSharedPtr<FJsonObject> Recipe = ReadJsonFile(Result, RecipeFile);
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	for (const TSharedPtr<FJsonValue>& Value : GetArrayOrEmpty(Recipe, TEXT("settings")))
	{
		const TSharedPtr<FJsonObject> Entry = Value->AsObject();
		const FString ClassPath = GetStringOr(Entry, TEXT("class"));
		UClass* Class = LoadClassByPath(ClassPath);
		if (!Class || !Class->HasAnyClassFlags(CLASS_Config))
		{
			AddFail(Result, FString::Printf(TEXT("%s is not a config (settings) class."), *ClassPath));
			continue;
		}
		UObject* Settings = Class->GetDefaultObject();
		const TSharedPtr<FJsonObject> Props = GetObjectOrNull(Entry, TEXT("props"));
		ImportProperties(Result, Settings, Props, Class->GetName());
		if (!Settings->TryUpdateDefaultConfigFile())
		{
			AddFail(Result, FString::Printf(TEXT("%s: default config file could not be written."), *Class->GetName()));
		}
		TSharedRef<FJsonObject> ReadBack = MakeShared<FJsonObject>();
		const TSharedRef<FJsonObject> Wanted = Props.IsValid() ? Props.ToSharedRef() : MakeShared<FJsonObject>();
		for (const auto& Pair : Wanted->Values)
		{
			if (const FProperty* Property = FindFProperty<FProperty>(Class, *Pair.Key))
			{
				FString Text;
				Property->ExportText_InContainer(0, Text, Settings, nullptr, Settings, PPF_None);
				ReadBack->SetStringField(Pair.Key, Text);
			}
		}
		TSharedRef<FJsonObject> ClassData = MakeShared<FJsonObject>();
		ClassData->SetObjectField(TEXT("props"), ReadBack);
		ClassData->SetStringField(TEXT("config_file"), FPaths::ConvertRelativePathToFull(Settings->GetDefaultConfigFilename()));
		Data->SetObjectField(ClassPath, ClassData);
	}
	SetData(Result, Data);
	return Result;
}

FALSBridgeResult UALSBridgeAssetToolset::DumpRigVM(const FString& AssetPath, const FString& OutputFile)
{
	FALSBridgeResult Result;
	const UBlueprint* Blueprint = LoadObject<UBlueprint>(nullptr, *AssetPath);
	UClass* Class = Blueprint ? Blueprint->GeneratedClass.Get() : nullptr;
	URigVMHost* Host = Class ? Cast<URigVMHost>(Class->GetDefaultObject()) : nullptr;
	URigVM* VM = Host ? Host->GetVM() : nullptr;
	if (!VM)
	{
		AddFail(Result, AssetPath + TEXT(": no RigVM (not a compiled RigVM Blueprint)."));
		return Result;
	}
	TArray<FString> Lines;
	Lines.Add(TEXT("# bytecode"));
	Lines.Append(VM->DumpByteCodeAsTextArray(Host->GetRigVMExtendedExecuteContext(), TArray<int32>(), false));
	const auto IsPlain = [](const FProperty* Property)
	{
		if (Property->IsA<FNumericProperty>() || Property->IsA<FBoolProperty>())
		{
			return true;
		}
		if (const FStructProperty* Struct = CastField<FStructProperty>(Property))
		{
			static const TSet<FName> Plain = {NAME_Vector, NAME_Vector2D, NAME_Quat, NAME_Rotator, NAME_Transform, NAME_Vector4};
			return Plain.Contains(Struct->Struct->GetFName());
		}
		return false;
	};
	const auto Hex = [](const uint8* Data, int32 Size)
	{
		FString Out;
		for (int32 Byte = 0; Byte < Size; ++Byte)
		{
			Out += FString::Printf(TEXT("%02x"), Data[Byte]);
		}
		return Out;
	};
	const auto DumpMemory = [&](const TCHAR* Title, const FRigVMMemoryStorageStruct& Memory)
	{
		Lines.Add(FString::Printf(TEXT("# %s (%d)"), Title, Memory.Num()));
		for (int32 Index = 0; Index < Memory.Num(); ++Index)
		{
			const FProperty* Property = Memory.GetProperty(Index);
			const uint8* Data = Memory.GetData<uint8>(Index);
			FString Bytes;
			if (IsPlain(Property))
			{
				Bytes = Hex(Data, Property->GetSize());
			}
			else if (const FArrayProperty* Array = CastField<FArrayProperty>(Property); Array && IsPlain(Array->Inner))
			{
				FScriptArrayHelper Helper(Array, Data);
				for (int32 Element = 0; Element < Helper.Num(); ++Element)
				{
					Bytes += Hex(Helper.GetRawPtr(Element), Array->Inner->GetSize()) + TEXT(" ");
				}
			}
			Lines.Add(FString::Printf(TEXT("%d %s [%s] = %s | %s"), Index, *Property->GetName(), *Property->GetCPPType(),
				*Memory.GetDataAsString(Index), *Bytes));
		}
	};
	DumpMemory(TEXT("literal"), VM->GetDefaultLiteralMemory());
	DumpMemory(TEXT("work"), VM->GetDefaultWorkMemory());
	if (!FFileHelper::SaveStringArrayToFile(Lines, *OutputFile, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		AddFail(Result, TEXT("could not write ") + OutputFile);
		return Result;
	}
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetStringField(TEXT("file"), OutputFile);
	Data->SetNumberField(TEXT("lines"), Lines.Num());
	SetData(Result, Data);
	return Result;
}
