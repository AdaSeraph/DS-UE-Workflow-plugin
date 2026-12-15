#include "AnimBuildPoseSearchLibrary.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "Modules/ModuleManager.h"
#include "PoseSearch/PoseSearchSchema.h"
#include "UObject/Package.h"
#include "PoseSearch/PoseSearchDerivedData.h"
#include "PoseSearch/PoseSearchIndex.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, AnimBuildEditor)

namespace
{
	template<typename T>
	T* CreateOrFind(const FString& PackagePath, const FString& AssetName, bool& bCreated)
	{
		const FString LongName = PackagePath / AssetName;
		bCreated = false;
		if (T* Existing = LoadObject<T>(nullptr, *(LongName + TEXT(".") + AssetName), nullptr, LOAD_NoWarn | LOAD_Quiet))
		{
			return Existing;
		}
		UPackage* Package = CreatePackage(*LongName);
		T* Asset = NewObject<T>(Package, *AssetName, RF_Public | RF_Standalone | RF_Transactional);
		FAssetRegistryModule::AssetCreated(Asset);
		Package->MarkPackageDirty();
		bCreated = true;
		return Asset;
	}
}

UPoseSearchSchema* UAnimBuildPoseSearchLibrary::CreateSchemaAsset(const FString& PackagePath, const FString& AssetName, USkeleton* Skeleton)
{
	if (!Skeleton || PackagePath.IsEmpty() || AssetName.IsEmpty())
	{
		return nullptr;
	}
	bool bCreated = false;
	UPoseSearchSchema* Schema = CreateOrFind<UPoseSearchSchema>(PackagePath, AssetName, bCreated);
	if (bCreated)
	{
		Schema->AddSkeleton(Skeleton);
	}
	return Schema;
}

UPoseSearchDatabase* UAnimBuildPoseSearchLibrary::CreateDatabaseAsset(const FString& PackagePath, const FString& AssetName, UPoseSearchSchema* Schema)
{
	if (!Schema || PackagePath.IsEmpty() || AssetName.IsEmpty())
	{
		return nullptr;
	}
	bool bCreated = false;
	UPoseSearchDatabase* Database = CreateOrFind<UPoseSearchDatabase>(PackagePath, AssetName, bCreated);
	Database->Modify();
	Database->Schema = Schema;
	return Database;
}

int32 UAnimBuildPoseSearchLibrary::ClearDatabaseAnimations(UPoseSearchDatabase* Database)
{
	if (!Database)
	{
		return 0;
	}
	Database->Modify();
	const int32 Num = Database->GetNumAnimationAssets();
	for (int32 Index = Num - 1; Index >= 0; --Index)
	{
		Database->RemoveAnimationAssetAt(Index);
	}
	return Num;
}

bool UAnimBuildPoseSearchLibrary::AddDatabaseAnimation(UPoseSearchDatabase* Database, UObject* AnimAsset,
	EPoseSearchMirrorOption MirrorOption, bool bDisableReselection, float SamplingRangeMin, float SamplingRangeMax)
{
	if (!Database || !AnimAsset)
	{
		return false;
	}
	FPoseSearchDatabaseAnimationAsset Entry;
	Entry.AnimAsset = AnimAsset;
	Entry.MirrorOption = MirrorOption;
	Entry.bDisableReselection = bDisableReselection;
	Entry.SamplingRange = FFloatInterval(SamplingRangeMin, SamplingRangeMax);
	Database->Modify();
	Database->AddAnimationAsset(Entry);
	return true;
}

int32 UAnimBuildPoseSearchLibrary::BuildDatabaseIndex(UPoseSearchDatabase* Database)
{
	using namespace UE::PoseSearch;
	if (!Database)
	{
		return -1;
	}
	const EAsyncBuildIndexResult Result = FAsyncPoseSearchDatabasesManagement::RequestAsyncBuildIndex(
		Database, ERequestAsyncBuildFlag::NewRequest | ERequestAsyncBuildFlag::WaitForCompletion);
	if (Result != EAsyncBuildIndexResult::Success)
	{
		return -1;
	}
	return Database->GetSearchIndex().GetNumPoses();
}

TArray<FString> UAnimBuildPoseSearchLibrary::DescribeDatabaseAnimations(const UPoseSearchDatabase* Database)
{
	TArray<FString> Lines;
	if (!Database)
	{
		return Lines;
	}
	const UEnum* MirrorEnum = StaticEnum<EPoseSearchMirrorOption>();
	for (int32 Index = 0; Index < Database->GetNumAnimationAssets(); ++Index)
	{
		if (const FPoseSearchDatabaseAnimationAsset* Entry = Database->GetDatabaseAnimationAsset(Index))
		{
			Lines.Add(FString::Printf(TEXT("%s|%s|%d|%d|%g|%g"),
				Entry->AnimAsset ? *Entry->AnimAsset->GetPathName() : TEXT("None"),
				*MirrorEnum->GetNameStringByValue(static_cast<int64>(Entry->MirrorOption)),
				Entry->bEnabled ? 1 : 0, Entry->bDisableReselection ? 1 : 0,
				Entry->SamplingRange.Min, Entry->SamplingRange.Max));
		}
	}
	return Lines;
}
