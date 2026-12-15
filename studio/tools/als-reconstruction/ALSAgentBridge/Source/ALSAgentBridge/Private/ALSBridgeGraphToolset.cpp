#include "ALSBridgeGraphToolset.h"

#include "ALSBridgeAssetBuilder.h"
#include "ALSBridgeBuilder.h"
#include "ALSBridgeControlRig.h"
#include "ALSBridgeExporter.h"
#include "ALSBridgeLevels.h"
#include "ALSBridgeMetaSound.h"
#include "Engine/World.h"
#include "ALSBridgeUtils.h"
#include "Engine/Blueprint.h"
#include "AssetCompilingManager.h"
#include "Misc/Paths.h"
#include "UObject/GarbageCollection.h"
#include "UObject/StrongObjectPtr.h"

using namespace UE::ALSBridge;

namespace
{
	int32 CountNodes(const TSharedPtr<FJsonObject>& Json)
	{
		int32 Count = 0;
		for (const TSharedPtr<FJsonValue>& Graph : GetArrayOrEmpty(Json, TEXT("graphs")))
		{
			for (const TSharedPtr<FJsonValue>& Node : GetArrayOrEmpty(Graph->AsObject(), TEXT("nodes")))
			{
				Count += 1 + CountNodes(Node->AsObject());
			}
		}
		for (const TSharedPtr<FJsonValue>& Interface : GetArrayOrEmpty(Json, TEXT("interfaces")))
		{
			Count += CountNodes(Interface->AsObject());
		}
		return Count;
	}

	FString FileNameForPackage(const FString& PackageName)
	{
		FString Name = PackageName;
		Name.RemoveFromStart(TEXT("/"));
		Name.ReplaceInline(TEXT("/"), TEXT("__"));
		return Name + TEXT(".json");
	}
}

FALSBridgeResult UALSBridgeGraphToolset::ExportAsset(const FString& AssetPath, const FString& OutputFile)
{
	FALSBridgeResult Result;
	UObject* Asset = LoadAssetByPath(AssetPath);
	if (!Asset)
	{
		AddFail(Result, FString::Printf(TEXT("Asset %s not found."), *AssetPath));
		return Result;
	}
	const TSharedRef<FJsonObject> Json = Export::ExportAsset(Result, Asset);
	WriteJsonFile(Result, OutputFile, Json);
	TSharedRef<FJsonObject> Summary = MakeShared<FJsonObject>();
	Summary->SetStringField(TEXT("class"), Asset->GetClass()->GetName());
	Summary->SetNumberField(TEXT("graphs"), GetArrayOrEmpty(Json, TEXT("graphs")).Num());
	Summary->SetNumberField(TEXT("nodes_recursive"), CountNodes(Json));
	SetData(Result, Summary);
	return Result;
}

FALSBridgeResult UALSBridgeGraphToolset::ExportAssets(const TArray<FString>& AssetPaths, const FString& OutputDir)
{
	FALSBridgeResult Result;
	TSharedRef<FJsonObject> Summary = MakeShared<FJsonObject>();
	// Load everything first (held strongly), then collect garbage once: the editor leaves unreferenced helper objects
	// outered to the assets (UEdGraphSchema_K2::SplitPin creates a "proto" K2Node_BreakStruct in the graph for every split
	// struct pin, without RF_Transient), which are never saved but would otherwise be exported whenever no garbage
	// collection had run since they were made.
	TArray<TPair<FString, TStrongObjectPtr<UObject>>> Loaded;
	for (const FString& Path : AssetPaths)
	{
		UObject* Asset = LoadAssetByPath(Path);
		if (!Asset)
		{
			AddFail(Result, FString::Printf(TEXT("Asset %s not found."), *Path));
			continue;
		}
		Loaded.Emplace(Path, TStrongObjectPtr<UObject>(Asset));
	}
	if (Loaded.Num())
	{
		// Deferred construction scripts (actors of a loaded level waiting for static mesh compilation) run first, so a
		// level is always exported after construction whatever the mesh compile timing; their replaced components
		// (TRASH_*) are then collected with the rest.
		FAssetCompilingManager::Get().FinishAllCompilation();
		CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
	}
	for (const TPair<FString, TStrongObjectPtr<UObject>>& Entry : Loaded)
	{
		const FString& Path = Entry.Key;
		UObject* Asset = Entry.Value.Get();
		FALSBridgeResult One;
		const TSharedRef<FJsonObject> Json = Export::ExportAsset(One, Asset);
		const FString File = FPaths::Combine(OutputDir, FileNameForPackage(Asset->GetOutermost()->GetName()));
		WriteJsonFile(One, File, Json);
		for (const FString& Issue : One.Issues)
		{
			(One.Status == TEXT("FAIL") ? AddFail : AddNotAssessed)(Result, Path + TEXT(": ") + Issue);
		}
		Summary->SetStringField(Path, File);
	}
	Result.OutputFile = OutputDir;
	SetData(Result, Summary);
	return Result;
}

FALSBridgeResult UALSBridgeGraphToolset::BuildFromRecipe(const FString& RecipeFile)
{
	FALSBridgeResult Result;
	const TSharedPtr<FJsonObject> Recipe = ReadJsonFile(Result, RecipeFile);
	if (!Recipe.IsValid())
	{
		return Result;
	}
	if (GetStringOr(Recipe, TEXT("format")) != TEXT("alsr/1"))
	{
		AddFail(Result, TEXT("Recipe format must be alsr/1."));
		return Result;
	}
	const FString AssetClass = GetStringOr(GetObjectOrNull(Recipe, TEXT("asset")), TEXT("class"));
	UClass* Class = LoadClassByPath(AssetClass);
	TSharedRef<FJsonObject> Report = MakeShared<FJsonObject>();
	if (ControlRig::IsControlRigBlueprintClass(Class))
	{
		ControlRig::BuildControlRig(Result, Recipe, Report);
	}
	else if (Class && Class->IsChildOf(UWorld::StaticClass()))
	{
		Levels::BuildLevel(Result, Recipe, Report);
	}
	else if (Class && Class->IsChildOf(UBlueprint::StaticClass()))
	{
		Build::BuildBlueprint(Result, Recipe, Report);
	}
	else if (MetaSound::IsMetaSoundClass(Class))
	{
		MetaSound::BuildMetaSound(Result, Recipe, Report);
	}
	else if (Class)
	{
		Assets::BuildAsset(Result, Recipe, Report);
	}
	else
	{
		AddFail(Result, FString::Printf(TEXT("Asset class %s not found."), *AssetClass));
	}
	SetData(Result, Report);
	return Result;
}

FALSBridgeResult UALSBridgeGraphToolset::CompileBlueprints(const TArray<FString>& AssetPaths)
{
	FALSBridgeResult Result;
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	for (const FString& Path : AssetPaths)
	{
		UBlueprint* Blueprint = Cast<UBlueprint>(LoadAssetByPath(Path));
		if (!Blueprint)
		{
			AddFail(Result, FString::Printf(TEXT("%s is not a Blueprint."), *Path));
			continue;
		}
		TArray<FString> Messages;
		Build::CompileBlueprint(Result, Blueprint, Messages);
		TArray<TSharedPtr<FJsonValue>> Values;
		for (const FString& Message : Messages)
		{
			Values.Add(MakeShared<FJsonValueString>(Message));
		}
		Data->SetArrayField(Path, Values);
	}
	SetData(Result, Data);
	return Result;
}
