#include "AnimBuildPoseSearchLibrary.h"

#include "Animation/MirrorDataTable.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Misc/PackageName.h"
#include "Modules/ModuleManager.h"
#include "PoseSearch/PoseSearchDerivedData.h"
#include "PoseSearch/PoseSearchFeatureChannel.h"
#include "PoseSearch/PoseSearchFeatureChannel_Curve.h"
#include "PoseSearch/PoseSearchIndex.h"
#include "PoseSearch/PoseSearchNormalizationSet.h"
#include "PoseSearch/PoseSearchSchema.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/Package.h"
#include "UObject/UnrealType.h"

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

	FString ToObjectPath(const FString& InPath)
	{
		FString Path = InPath.TrimStartAndEnd();
		if (Path.StartsWith(TEXT("/All/")))
		{
			Path = Path.Mid(4);
		}
		if (!Path.Contains(TEXT(".")))
		{
			Path = Path + TEXT(".") + FPackageName::GetShortName(Path);
		}
		return Path;
	}

	FString JsonToString(const TSharedRef<FJsonObject>& Obj)
	{
		FString Out;
		TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Obj, Writer);
		return Out;
	}

	TSharedRef<FJsonObject> DumpChannelToJson(const UPoseSearchFeatureChannel* Channel)
	{
		TSharedRef<FJsonObject> Obj = MakeShared<FJsonObject>();
		if (!Channel)
		{
			return Obj;
		}
		Obj->SetStringField(TEXT("class"), Channel->GetClass()->GetName());
		Obj->SetStringField(TEXT("name"), Channel->GetName());
		Obj->SetNumberField(TEXT("channel_cardinality"), Channel->GetChannelCardinality());
		Obj->SetNumberField(TEXT("channel_data_offset"), Channel->GetChannelDataOffset());

		TSharedRef<FJsonObject> Props = MakeShared<FJsonObject>();
		for (TFieldIterator<FProperty> It(Channel->GetClass()); It; ++It)
		{
			const FProperty* Prop = *It;
			if (Prop->GetOwnerClass() == UObject::StaticClass() ||
				Prop->HasAnyPropertyFlags(CPF_Transient) ||
				Prop->GetName() == TEXT("SubChannels"))
			{
				continue;
			}
			FString Val;
			Prop->ExportText_InContainer(0, Val, Channel, Channel, nullptr, PPF_None);
			if (!Val.IsEmpty() && Val != TEXT("None") && Val != TEXT("()"))
			{
				Props->SetStringField(Prop->GetName(), Val.Left(800));
			}
		}
		Obj->SetObjectField(TEXT("properties"), Props);

		TConstArrayView<TObjectPtr<UPoseSearchFeatureChannel>> SubChannels = Channel->GetSubChannels();
		if (!SubChannels.IsEmpty())
		{
			TArray<TSharedPtr<FJsonValue>> Subs;
			for (const TObjectPtr<UPoseSearchFeatureChannel>& Sub : SubChannels)
			{
				if (Sub)
				{
					Subs.Add(MakeShared<FJsonValueObject>(DumpChannelToJson(Sub)));
				}
			}
			Obj->SetArrayField(TEXT("sub_channels"), Subs);
		}
		return Obj;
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

UPoseSearchFeatureChannel_Curve* UAnimBuildPoseSearchLibrary::AddSchemaCurveChannel(
	UPoseSearchSchema* Schema,
	FName CurveName,
	float Weight,
	float SampleTimeOffset,
	bool bUseCharacterPose,
	FName NormalizationGroup)
{
	if (!Schema || CurveName.IsNone())
	{
		return nullptr;
	}

	UPoseSearchFeatureChannel_Curve* Channel = NewObject<UPoseSearchFeatureChannel_Curve>(
		Schema, NAME_None, RF_Transactional);
	if (!Channel)
	{
		return nullptr;
	}

	Channel->CurveName = CurveName;
	Channel->SampleRole = Schema->GetDefaultRole();
	Channel->SampleTimeOffset = SampleTimeOffset;
	Channel->InputQueryPose = bUseCharacterPose
		? EInputQueryPose::UseCharacterPose
		: EInputQueryPose::UseContinuingPose;
#if WITH_EDITORONLY_DATA
	Channel->Weight = Weight;
	Channel->NormalizationGroup = NormalizationGroup;
#endif

	Schema->Modify();
	Schema->AddChannel(Channel);
#if WITH_EDITOR
	FProperty* ChannelsProp = FindFProperty<FProperty>(UPoseSearchSchema::StaticClass(), TEXT("Channels"));
	FPropertyChangedEvent ChangedEvent(ChannelsProp, EPropertyChangeType::ArrayAdd);
	Schema->PostEditChangeProperty(ChangedEvent);
#endif
	Schema->MarkPackageDirty();
	return Channel;
}

int32 UAnimBuildPoseSearchLibrary::ClearSchemaChannels(UPoseSearchSchema* Schema, UClass* ChannelClass)
{
	if (!Schema)
	{
		return 0;
	}

	FArrayProperty* ChannelsProp = FindFProperty<FArrayProperty>(UPoseSearchSchema::StaticClass(), TEXT("Channels"));
	if (!ChannelsProp)
	{
		return 0;
	}

	Schema->Modify();
	FScriptArrayHelper ArrayHelper(ChannelsProp, ChannelsProp->ContainerPtrToValuePtr<void>(Schema));
	int32 RemovedCount = 0;

	if (!ChannelClass)
	{
		RemovedCount = ArrayHelper.Num();
		ArrayHelper.EmptyValues();
	}
	else
	{
		FObjectPropertyBase* InnerObjProp = CastField<FObjectPropertyBase>(ChannelsProp->Inner);
		if (!InnerObjProp)
		{
			return 0;
		}
		for (int32 Index = ArrayHelper.Num() - 1; Index >= 0; --Index)
		{
			UObject* ElemObj = InnerObjProp->GetObjectPropertyValue(ArrayHelper.GetRawPtr(Index));
			if (ElemObj && ElemObj->IsA(ChannelClass))
			{
				ArrayHelper.RemoveValues(Index, 1);
				++RemovedCount;
			}
		}
	}

#if WITH_EDITOR
	FPropertyChangedEvent ChangedEvent(ChannelsProp, EPropertyChangeType::ArrayClear);
	Schema->PostEditChangeProperty(ChangedEvent);
#endif
	Schema->MarkPackageDirty();
	return RemovedCount;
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

FString UAnimBuildPoseSearchLibrary::DumpSchemaToJson(const FString& SchemaAssetPath)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UPoseSearchSchema* Schema = LoadObject<UPoseSearchSchema>(nullptr, *ToObjectPath(SchemaAssetPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Schema)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load UPoseSearchSchema at '%s'"), *SchemaAssetPath));
		return JsonToString(Out);
	}

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("asset"), Schema->GetPathName());
	Out->SetNumberField(TEXT("sample_rate"), Schema->SampleRate);
	Out->SetNumberField(TEXT("schema_cardinality"), Schema->SchemaCardinality);
#if WITH_EDITORONLY_DATA
	const UEnum* PreprocEnum = StaticEnum<EPoseSearchDataPreprocessor>();
	Out->SetStringField(TEXT("data_preprocessor"), PreprocEnum ? PreprocEnum->GetNameStringByValue(static_cast<int64>(Schema->DataPreprocessor)) : TEXT("Unknown"));
	Out->SetNumberField(TEXT("number_of_permutations"), Schema->NumberOfPermutations);
#endif

	TArray<TSharedPtr<FJsonValue>> SkelsJson;
	for (const FPoseSearchRoledSkeleton& RS : Schema->GetRoledSkeletons())
	{
		TSharedRef<FJsonObject> SObj = MakeShared<FJsonObject>();
		SObj->SetStringField(TEXT("role"), RS.Role.ToString());
		SObj->SetStringField(TEXT("skeleton"), RS.Skeleton ? RS.Skeleton->GetPathName() : TEXT("None"));
		SObj->SetStringField(TEXT("mirror_data_table"), RS.MirrorDataTable ? RS.MirrorDataTable->GetPathName() : TEXT("None"));
		TArray<TSharedPtr<FJsonValue>> BonesJson;
		for (const FBoneReference& B : RS.BoneReferences)
		{
			BonesJson.Add(MakeShared<FJsonValueString>(B.BoneName.ToString()));
		}
		SObj->SetArrayField(TEXT("bones"), BonesJson);
		SkelsJson.Add(MakeShared<FJsonValueObject>(SObj));
	}
	Out->SetArrayField(TEXT("skeletons"), SkelsJson);

	TArray<TSharedPtr<FJsonValue>> ChannelsJson;
	for (const TObjectPtr<UPoseSearchFeatureChannel>& Ch : Schema->GetChannels())
	{
		if (Ch)
		{
			ChannelsJson.Add(MakeShared<FJsonValueObject>(DumpChannelToJson(Ch)));
		}
	}
	Out->SetArrayField(TEXT("channels"), ChannelsJson);
	return JsonToString(Out);
}

FString UAnimBuildPoseSearchLibrary::DumpDatabaseToJson(const FString& DatabaseAssetPath, bool bIncludeAllEntries)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UPoseSearchDatabase* DB = LoadObject<UPoseSearchDatabase>(nullptr, *ToObjectPath(DatabaseAssetPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!DB)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load UPoseSearchDatabase at '%s'"), *DatabaseAssetPath));
		return JsonToString(Out);
	}

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("asset"), DB->GetPathName());
	Out->SetStringField(TEXT("schema"), DB->Schema ? DB->Schema->GetPathName() : TEXT("None"));

	const UEnum* ModeEnum = StaticEnum<EPoseSearchMode>();
	Out->SetStringField(TEXT("pose_search_mode"), ModeEnum ? ModeEnum->GetNameStringByValue(static_cast<int64>(DB->PoseSearchMode)) : TEXT("Unknown"));
	Out->SetNumberField(TEXT("continuing_pose_cost_bias"), DB->ContinuingPoseCostBias);
	Out->SetNumberField(TEXT("base_cost_bias"), DB->BaseCostBias);
	Out->SetNumberField(TEXT("looping_cost_bias"), DB->LoopingCostBias);
	Out->SetNumberField(TEXT("kdtree_query_num_neighbors"), DB->KDTreeQueryNumNeighbors);
#if WITH_EDITORONLY_DATA
	Out->SetNumberField(TEXT("number_of_principal_components"), DB->NumberOfPrincipalComponents);
	Out->SetStringField(TEXT("normalization_set"), DB->NormalizationSet ? DB->NormalizationSet->GetPathName() : TEXT("None"));
#endif

	TArray<TSharedPtr<FJsonValue>> TagsJson;
	for (const FName& T : DB->Tags)
	{
		TagsJson.Add(MakeShared<FJsonValueString>(T.ToString()));
	}
	Out->SetArrayField(TEXT("tags"), TagsJson);

	// Ensure index is ready or queryable (use NewRequest|WaitForCompletion because ContinueRequest|WaitForCompletion
	// triggers check(Task->GetState() != Notstarted) in UE 5.8 PoseSearchDerivedData.cpp if an existing task was Notstarted!)
	using namespace UE::PoseSearch;
	int32 NumIndexedPoses = 0;
	EAsyncBuildIndexResult BuildRes = FAsyncPoseSearchDatabasesManagement::RequestAsyncBuildIndex(
		DB, ERequestAsyncBuildFlag::ContinueRequest);
	if (BuildRes != EAsyncBuildIndexResult::Success)
	{
		BuildRes = FAsyncPoseSearchDatabasesManagement::RequestAsyncBuildIndex(
			DB, ERequestAsyncBuildFlag::NewRequest | ERequestAsyncBuildFlag::WaitForCompletion);
	}
	if (BuildRes == EAsyncBuildIndexResult::Success)
	{
		const FSearchIndex& SearchIdx = DB->GetSearchIndex();
		NumIndexedPoses = SearchIdx.GetNumPoses();
#if WITH_EDITORONLY_DATA
		TSharedRef<FJsonObject> StatsObj = MakeShared<FJsonObject>();
		StatsObj->SetNumberField(TEXT("average_speed_cm_s"), SearchIdx.Stats.AverageSpeed);
		StatsObj->SetNumberField(TEXT("max_speed_cm_s"), SearchIdx.Stats.MaxSpeed);
		StatsObj->SetNumberField(TEXT("average_accel_cm_s2"), SearchIdx.Stats.AverageAcceleration);
		StatsObj->SetNumberField(TEXT("max_accel_cm_s2"), SearchIdx.Stats.MaxAcceleration);
		StatsObj->SetNumberField(TEXT("pca_explained_variance"), SearchIdx.PCAExplainedVarianceEditorOnly);
		Out->SetObjectField(TEXT("index_stats"), StatsObj);
#endif
	}

	const int32 TotalAnims = DB->GetNumAnimationAssets();
	Out->SetNumberField(TEXT("num_animation_assets"), TotalAnims);
	Out->SetNumberField(TEXT("animation_asset_count"), TotalAnims);
	Out->SetNumberField(TEXT("num_indexed_poses"), NumIndexedPoses);

	const int32 MaxToDump = bIncludeAllEntries ? TotalAnims : FMath::Min(TotalAnims, 25);
	const UEnum* MirrorEnum = StaticEnum<EPoseSearchMirrorOption>();
	TArray<TSharedPtr<FJsonValue>> EntriesJson;
	int32 EnabledCount = 0;
	int32 DisableReselectCount = 0;
	int32 RootMotionCount = 0;

	for (int32 i = 0; i < TotalAnims; ++i)
	{
		const FPoseSearchDatabaseAnimationAsset* Entry = DB->GetDatabaseAnimationAsset(i);
		if (!Entry) continue;
#if WITH_EDITORONLY_DATA
		if (Entry->bEnabled) ++EnabledCount;
		if (Entry->bDisableReselection) ++DisableReselectCount;
		if (Entry->IsRootMotionEnabled()) ++RootMotionCount;
#endif
		if (i < MaxToDump)
		{
			TSharedRef<FJsonObject> EObj = MakeShared<FJsonObject>();
			EObj->SetNumberField(TEXT("index"), i);
			EObj->SetStringField(TEXT("asset"), Entry->AnimAsset ? Entry->AnimAsset->GetPathName() : TEXT("None"));
			EObj->SetStringField(TEXT("class"), Entry->AnimAsset ? Entry->AnimAsset->GetClass()->GetName() : TEXT("None"));
#if WITH_EDITORONLY_DATA
			EObj->SetBoolField(TEXT("enabled"), Entry->bEnabled);
			EObj->SetBoolField(TEXT("disable_reselection"), Entry->bDisableReselection);
			EObj->SetBoolField(TEXT("looping"), Entry->IsLooping());
			EObj->SetBoolField(TEXT("root_motion"), Entry->IsRootMotionEnabled());
			EObj->SetStringField(TEXT("mirror_option"), MirrorEnum ? MirrorEnum->GetNameStringByValue(static_cast<int64>(Entry->MirrorOption)) : TEXT("Unknown"));
			EObj->SetNumberField(TEXT("range_min"), Entry->SamplingRange.Min);
			EObj->SetNumberField(TEXT("range_max"), Entry->SamplingRange.Max);
#endif
			EntriesJson.Add(MakeShared<FJsonValueObject>(EObj));
		}
	}

	Out->SetNumberField(TEXT("enabled_count"), EnabledCount);
	Out->SetNumberField(TEXT("disable_reselection_count"), DisableReselectCount);
	Out->SetNumberField(TEXT("root_motion_enabled_count"), RootMotionCount);
	Out->SetBoolField(TEXT("entries_truncated"), TotalAnims > MaxToDump);
	Out->SetArrayField(TEXT("entries"), EntriesJson);
	return JsonToString(Out);
}

FString UAnimBuildPoseSearchLibrary::ProbeDatabaseToJson(const FString& DatabaseAssetPath, const FString& FilterOrPreset, int32 TopN)
{
	using namespace UE::PoseSearch;
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UPoseSearchDatabase* DB = LoadObject<UPoseSearchDatabase>(nullptr, *ToObjectPath(DatabaseAssetPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!DB || !DB->Schema)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load UPoseSearchDatabase or its Schema at '%s'"), *DatabaseAssetPath));
		return JsonToString(Out);
	}

	const EAsyncBuildIndexResult Result = FAsyncPoseSearchDatabasesManagement::RequestAsyncBuildIndex(
		DB, ERequestAsyncBuildFlag::NewRequest | ERequestAsyncBuildFlag::WaitForCompletion);
	if (Result != EAsyncBuildIndexResult::Success)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("Failed to build or access PoseSearch index"));
		return JsonToString(Out);
	}

	const FSearchIndex& Idx = DB->GetSearchIndex();
	const int32 SampleRate = FMath::Max(1, DB->Schema->SampleRate);

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetBoolField(TEXT("ready"), true);
	Out->SetStringField(TEXT("database"), DB->GetPathName());
	Out->SetStringField(TEXT("schema"), DB->Schema->GetPathName());
	Out->SetNumberField(TEXT("total_poses"), Idx.GetNumPoses());
	Out->SetNumberField(TEXT("num_indexed_poses"), Idx.GetNumPoses());
	Out->SetNumberField(TEXT("total_index_assets"), Idx.Assets.Num());
#if WITH_EDITORONLY_DATA
	Out->SetNumberField(TEXT("average_speed_cm_s"), Idx.Stats.AverageSpeed);
	Out->SetNumberField(TEXT("max_speed_cm_s"), Idx.Stats.MaxSpeed);
#endif

	const FString FilterClean = FilterOrPreset.TrimStartAndEnd();
	TArray<TSharedPtr<FJsonValue>> SlicesJson;
	for (int32 i = 0; i < Idx.Assets.Num() && SlicesJson.Num() < FMath::Max(1, TopN); ++i)
	{
		const FSearchIndexAsset& Slice = Idx.Assets[i];
		const FPoseSearchDatabaseAnimationAsset* Source = DB->GetDatabaseAnimationAsset(Slice.GetSourceAssetIdx());
		const FString AssetPath = (Source && Source->AnimAsset) ? Source->AnimAsset->GetPathName() : TEXT("None");
		if (!FilterClean.IsEmpty() && !AssetPath.Contains(FilterClean, ESearchCase::IgnoreCase))
		{
			continue;
		}
		TSharedRef<FJsonObject> SObj = MakeShared<FJsonObject>();
		SObj->SetNumberField(TEXT("index_asset_idx"), i);
		SObj->SetNumberField(TEXT("source_asset_idx"), Slice.GetSourceAssetIdx());
		SObj->SetStringField(TEXT("asset"), AssetPath);
		SObj->SetBoolField(TEXT("mirrored"), Slice.IsMirrored());
		SObj->SetBoolField(TEXT("looping"), Slice.IsLooping());
		SObj->SetBoolField(TEXT("disable_reselection"), Slice.IsDisableReselection());
		SObj->SetNumberField(TEXT("first_pose_idx"), Slice.GetFirstPoseIdx());
		SObj->SetNumberField(TEXT("num_poses"), Slice.GetNumPoses());
		SObj->SetNumberField(TEXT("start_time_s"), Slice.GetFirstSampleTime(SampleRate));
		SObj->SetNumberField(TEXT("end_time_s"), Slice.GetLastSampleTime(SampleRate));
		SlicesJson.Add(MakeShared<FJsonValueObject>(SObj));
	}
	Out->SetArrayField(TEXT("indexed_slices"), SlicesJson);
	return JsonToString(Out);
}
