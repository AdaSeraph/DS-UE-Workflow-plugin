#include "AnimLocoAdapterLibrary.h"

#include "Animation/AnimInstance.h"
#include "AssetRegistry/AssetData.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetRegistry/IAssetRegistry.h"
#include "Components/ActorComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/Blueprint.h"
#include "Engine/SCS_Node.h"
#include "Engine/SimpleConstructionScript.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/UserDefinedEnum.h"
#include "GameFramework/Actor.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Misc/App.h"
#include "Misc/PackageName.h"
#include "Runtime/Launch/Resources/Version.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/UObjectIterator.h"
#include "UObject/UnrealType.h"

namespace
{
	FString JsonToString(const TSharedRef<FJsonObject>& Obj)
	{
		FString Out;
		TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
		FJsonSerializer::Serialize(Obj, Writer);
		return Out;
	}

	FString NormalizeObjectPath(const FString& InPath)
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

	FString ExportProp(const FProperty* Prop, const void* Container)
	{
		if (!Prop || !Container)
		{
			return FString();
		}
		FString Value;
		Prop->ExportText_InContainer(0, Value, Container, Container, nullptr, PPF_None);
		return Value;
	}

	TSharedRef<FJsonObject> ExportNonDefaultObjectProperties(const UObject* Obj, int32 MaxLen = 1000)
	{
		TSharedRef<FJsonObject> PropsObj = MakeShared<FJsonObject>();
		if (!Obj)
		{
			return PropsObj;
		}
		UClass* Cls = Obj->GetClass();
		for (TFieldIterator<FProperty> It(Cls); It; ++It)
		{
			const FProperty* Prop = *It;
			if (!Prop || Prop->GetOwnerClass() == UObject::StaticClass() ||
				Prop->GetOwnerClass() == UActorComponent::StaticClass() ||
				Prop->HasAnyPropertyFlags(CPF_Transient))
			{
				continue;
			}
			const FString Val = ExportProp(Prop, Obj);
			if (!Val.IsEmpty() && Val != TEXT("None") && Val != TEXT("()"))
			{
				PropsObj->SetStringField(Prop->GetName(), Val.Left(MaxLen));
			}
		}
		return PropsObj;
	}

	void ReadReflectedProperties(const UStruct* Struct, const void* Container, TSharedRef<FJsonObject> OutJson, const TArray<const TCHAR*>& PropNames)
	{
		if (!Struct || !Container)
		{
			return;
		}
		for (const TCHAR* Name : PropNames)
		{
			const FProperty* Prop = FindFProperty<FProperty>(Struct, Name);
			if (!Prop)
			{
				continue;
			}
			const void* ValuePtr = Prop->ContainerPtrToValuePtr<void>(Container);
			if (const FBoolProperty* BoolProp = CastField<FBoolProperty>(Prop))
			{
				OutJson->SetBoolField(Name, BoolProp->GetPropertyValue(ValuePtr));
			}
			else if (const FNumericProperty* NumProp = CastField<FNumericProperty>(Prop))
			{
				if (NumProp->IsEnum())
				{
					UEnum* Enum = NumProp->GetIntPropertyEnum();
					const int64 Val = NumProp->GetSignedIntPropertyValue(ValuePtr);
					OutJson->SetStringField(Name, Enum ? Enum->GetDisplayNameTextByValue(Val).ToString() : ExportProp(Prop, Container));
				}
				else if (NumProp->IsFloatingPoint())
				{
					OutJson->SetNumberField(Name, NumProp->GetFloatingPointPropertyValue(ValuePtr));
				}
				else
				{
					OutJson->SetNumberField(Name, static_cast<double>(NumProp->GetSignedIntPropertyValue(ValuePtr)));
				}
			}
			else
			{
				OutJson->SetStringField(Name, ExportProp(Prop, Container));
			}
		}
	}

	/** Deep-inspects a UMoverComponent (native or SCS template) for MovementModes map and SharedSettings subobjects. */
	TSharedRef<FJsonObject> InspectMoverComponentObject(UObject* MoverComp)
	{
		TSharedRef<FJsonObject> MoverJson = MakeShared<FJsonObject>();
		if (!MoverComp)
		{
			return MoverJson;
		}
		UClass* CompClass = MoverComp->GetClass();
		MoverJson->SetStringField(TEXT("component_name"), MoverComp->GetName());
		MoverJson->SetStringField(TEXT("component_class"), CompClass->GetPathName());

		if (const FProperty* StartModeProp = FindFProperty<FProperty>(CompClass, TEXT("StartingMovementMode")))
		{
			MoverJson->SetStringField(TEXT("starting_movement_mode"), ExportProp(StartModeProp, MoverComp));
		}
		if (const FClassProperty* BackendProp = FindFProperty<FClassProperty>(CompClass, TEXT("BackendClass")))
		{
			UClass* BackendCls = Cast<UClass>(BackendProp->GetObjectPropertyValue_InContainer(MoverComp));
			MoverJson->SetStringField(TEXT("backend_class"), BackendCls ? BackendCls->GetPathName() : TEXT("Default"));
		}

		// Extract MovementModes: TMap<FName, TObjectPtr<UBaseMovementMode>>
		if (const FMapProperty* ModesMapProp = FindFProperty<FMapProperty>(CompClass, TEXT("MovementModes")))
		{
			FScriptMapHelper MapHelper(ModesMapProp, ModesMapProp->ContainerPtrToValuePtr<void>(MoverComp));
			TSharedRef<FJsonObject> ModesObj = MakeShared<FJsonObject>();
			for (FScriptMapHelper::FIterator It(MapHelper); It; ++It)
			{
				FString KeyStr;
				ModesMapProp->KeyProp->ExportTextItem_Direct(KeyStr, MapHelper.GetKeyPtr(It), nullptr, MoverComp, PPF_None);
				UObject* ModeObj = nullptr;
				if (const FObjectPropertyBase* ValObjProp = CastField<FObjectPropertyBase>(ModesMapProp->ValueProp))
				{
					ModeObj = ValObjProp->GetObjectPropertyValue(MapHelper.GetValuePtr(It));
				}
				TSharedRef<FJsonObject> ModeEntry = MakeShared<FJsonObject>();
				if (ModeObj)
				{
					ModeEntry->SetStringField(TEXT("class"), ModeObj->GetClass()->GetPathName());
					ModeEntry->SetObjectField(TEXT("properties"), ExportNonDefaultObjectProperties(ModeObj, 800));
				}
				else
				{
					ModeEntry->SetStringField(TEXT("class"), TEXT("None"));
				}
				ModesObj->SetObjectField(KeyStr, ModeEntry);
			}
			MoverJson->SetObjectField(TEXT("movement_modes"), ModesObj);
		}

		// Extract SharedSettings: TArray<TObjectPtr<UObject>> (e.g. UCommonLegacyMovementSettings: MaxSpeed, Acceleration, Deceleration)
		if (const FArrayProperty* SharedProp = FindFProperty<FArrayProperty>(CompClass, TEXT("SharedSettings")))
		{
			FScriptArrayHelper ArrHelper(SharedProp, SharedProp->ContainerPtrToValuePtr<void>(MoverComp));
			TArray<TSharedPtr<FJsonValue>> SettingsArr;
			if (const FObjectPropertyBase* InnerObjProp = CastField<FObjectPropertyBase>(SharedProp->Inner))
			{
				for (int32 i = 0; i < ArrHelper.Num(); ++i)
				{
					if (UObject* SettingObj = InnerObjProp->GetObjectPropertyValue(ArrHelper.GetRawPtr(i)))
					{
						TSharedRef<FJsonObject> SJson = MakeShared<FJsonObject>();
						SJson->SetStringField(TEXT("class"), SettingObj->GetClass()->GetPathName());
						SJson->SetObjectField(TEXT("properties"), ExportNonDefaultObjectProperties(SettingObj, 800));
						SettingsArr.Add(MakeShared<FJsonValueObject>(SJson));
					}
				}
			}
			MoverJson->SetArrayField(TEXT("shared_settings"), SettingsArr);
		}

		MoverJson->SetObjectField(TEXT("raw_properties"), ExportNonDefaultObjectProperties(MoverComp, 800));
		return MoverJson;
	}
}

void UAnimLocoAdapterLibrary::EnsureAssetRegistryReady()
{
	IAssetRegistry& AR = FModuleManager::LoadModuleChecked<FAssetRegistryModule>(TEXT("AssetRegistry")).Get();
	static bool bSearchedAllOnce = false;
	if (!bSearchedAllOnce && IsRunningCommandlet())
	{
		bSearchedAllOnce = true;
		AR.SearchAllAssets(true);
	}
	if (AR.IsLoadingAssets())
	{
		AR.WaitForCompletion();
	}
}

FString UAnimLocoAdapterLibrary::DetectArchitectureToJson(const TArray<FString>& ContentRoots)
{
	EnsureAssetRegistryReady();
	IAssetRegistry& AR = FModuleManager::LoadModuleChecked<FAssetRegistryModule>(TEXT("AssetRegistry")).Get();

	UClass* ALSV4CharClass = FindObject<UClass>(nullptr, TEXT("/Script/ALSV4_CPP.ALSBaseCharacter"));
	UClass* ALSRCharClass = FindObject<UClass>(nullptr, TEXT("/Script/ALS.AlsCharacter"));
	UClass* ALSRAnimClass = FindObject<UClass>(nullptr, TEXT("/Script/ALS.AlsAnimationInstance"));
	UClass* GARCharClass = FindObject<UClass>(nullptr, TEXT("/Script/GAR.GarCharacter"));
	if (!GARCharClass) GARCharClass = FindObject<UClass>(nullptr, TEXT("/Script/Gar.GarCharacter"));
	UClass* GASPRCharClass = FindObject<UClass>(nullptr, TEXT("/Script/GASP.GaspCharacter"));
	UClass* MoverCompClass = FindObject<UClass>(nullptr, TEXT("/Script/Mover.MoverComponent"));
	UClass* ChooserClass = FindObject<UClass>(nullptr, TEXT("/Script/Chooser.ChooserTable"));
	UClass* PoseSearchDbClass = FindObject<UClass>(nullptr, TEXT("/Script/PoseSearch.PoseSearchDatabase"));
	UClass* PoseSearchSchemaClass = FindObject<UClass>(nullptr, TEXT("/Script/PoseSearch.PoseSearchSchema"));
	UClass* AnimBuildMMClass = FindObject<UClass>(nullptr, TEXT("/Script/AnimBuildRuntime.AnimBuildMotionMatchingAnimInstance"));

	FARFilter Filter;
	Filter.bRecursivePaths = true;
	if (!ContentRoots.IsEmpty())
	{
		for (const FString& Root : ContentRoots)
		{
			if (Root.StartsWith(TEXT("/")))
			{
				Filter.PackagePaths.Add(FName(*Root));
			}
		}
	}

	TArray<FAssetData> AllAssets;
	if (Filter.PackagePaths.IsEmpty())
	{
		AR.GetAllAssets(AllAssets, true);
	}
	else
	{
		AR.GetAssets(Filter, AllAssets);
	}

	TArray<FString> Characters, MoverCharacters, MainABPs, LayerABPs, Interfaces, Choosers, Schemas, Databases, Skeletons, Enums, MoverModes;
	bool bHasGaspalsMount = false;
	bool bHasGarMount = false;
	bool bHasAlsMount = false;
	bool bHasGaspPluginMount = false;
	bool bHasAlsv4Mount = false;
	bool bHasOverlaySystem = false;
	bool bHasAlsBpV1ToV4 = false;

	for (const FAssetData& Asset : AllAssets)
	{
		const FString PkgName = Asset.PackageName.ToString();
		if (PkgName.StartsWith(TEXT("/Engine/")) || PkgName.Contains(TEXT("/StarterContent/")) || PkgName.Contains(TEXT("/LevelPrototyping/")))
		{
			continue;
		}
		if (PkgName.StartsWith(TEXT("/GASPALS/"))) bHasGaspalsMount = true;
		if (PkgName.StartsWith(TEXT("/GAR/"))) bHasGarMount = true;
		if (PkgName.StartsWith(TEXT("/ALS/"))) bHasAlsMount = true;
		if (PkgName.StartsWith(TEXT("/GASP/"))) bHasGaspPluginMount = true;
		if (PkgName.StartsWith(TEXT("/ALSV4_CPP/"))) bHasAlsv4Mount = true;
		if (PkgName.Contains(TEXT("OverlaySystem")) || PkgName.Contains(TEXT("ABP_LayerBlending"))) bHasOverlaySystem = true;
		if (PkgName.Contains(TEXT("AdvancedLocomotionV"))) bHasAlsBpV1ToV4 = true;

		const FName ClassName = Asset.AssetClassPath.GetAssetName();
		const FString AssetName = Asset.AssetName.ToString();

		if (ClassName == TEXT("ChooserTable"))
		{
			Choosers.Add(PkgName);
		}
		else if (ClassName == TEXT("PoseSearchSchema"))
		{
			Schemas.Add(PkgName);
		}
		else if (ClassName == TEXT("PoseSearchDatabase"))
		{
			Databases.Add(PkgName);
		}
		else if (ClassName == TEXT("Skeleton"))
		{
			Skeletons.Add(PkgName);
		}
		else if (ClassName == TEXT("UserDefinedEnum"))
		{
			if (!PkgName.StartsWith(TEXT("/Niagara/")) && !AssetName.StartsWith(TEXT("ENiagara")) && !AssetName.StartsWith(TEXT("Eniagara")))
			{
				Enums.Add(PkgName);
			}
		}
		else if (ClassName == TEXT("AnimBlueprint"))
		{
			if (AssetName.StartsWith(TEXT("ALI_")))
			{
				Interfaces.Add(PkgName);
			}
			else if (AssetName.Contains(TEXT("Overlay")) || AssetName.Contains(TEXT("Layer")))
			{
				LayerABPs.Add(PkgName);
			}
			else
			{
				MainABPs.Add(PkgName);
			}
		}
		else if (ClassName == TEXT("Blueprint"))
		{
			FString NativeParent;
			Asset.GetTagValue(TEXT("NativeParentClass"), NativeParent);
			FString ParentTag;
			Asset.GetTagValue(TEXT("ParentClass"), ParentTag);
			const FString CombinedParent = NativeParent + TEXT(" ") + ParentTag;

			if (CombinedParent.Contains(TEXT("MovementMode")) || CombinedParent.Contains(TEXT("LayeredMove")) ||
				AssetName.StartsWith(TEXT("BP_MovementMode_")) || AssetName.StartsWith(TEXT("BP_MovementTransition_")))
			{
				MoverModes.Add(PkgName);
			}
			else if (CombinedParent.Contains(TEXT("GarCharacter")) || CombinedParent.Contains(TEXT("Mover")) ||
				(AssetName.Contains(TEXT("Mover")) && AssetName.Contains(TEXT("Character"))) ||
				AssetName.Contains(TEXT("B_Gar_Character")))
			{
				Characters.Add(PkgName);
				MoverCharacters.Add(PkgName);
			}
			else if (AssetName.Contains(TEXT("SandboxCharacter")) || AssetName.Contains(TEXT("ALS_Character")) ||
				AssetName.Contains(TEXT("B_Als_Character")) || AssetName.Contains(TEXT("B_Gasp_Character")) ||
				AssetName.StartsWith(TEXT("CBP_")) || AssetName.StartsWith(TEXT("BP_Walker")) ||
				CombinedParent.Contains(TEXT("AlsCharacter")) || CombinedParent.Contains(TEXT("ALSBaseCharacter")))
			{
				Characters.Add(PkgName);
			}
		}
	}

	FString PrimaryArch = TEXT("Unknown");
	TArray<FString> DetectedFamilies;
	if (bHasGaspalsMount || (bHasOverlaySystem && !Choosers.IsEmpty() && !bHasGarMount))
	{
		DetectedFamilies.Add(TEXT("GASPALS"));
	}
	if (bHasGarMount || GARCharClass != nullptr)
	{
		DetectedFamilies.Add(TEXT("GASP-ALS-R"));
	}
	if (bHasGaspPluginMount || GASPRCharClass != nullptr)
	{
		DetectedFamilies.Add(TEXT("GASP-Refactored"));
	}
	if (ALSRCharClass != nullptr || bHasAlsMount)
	{
		DetectedFamilies.Add(TEXT("ALS-Refactored"));
	}
	if (ALSV4CharClass != nullptr || bHasAlsv4Mount)
	{
		DetectedFamilies.Add(TEXT("ALS-Community (ALSV4_CPP)"));
	}
	if (!Choosers.IsEmpty() && !Databases.IsEmpty())
	{
		DetectedFamilies.Add((!MoverModes.IsEmpty() || !MoverCharacters.IsEmpty()) ? TEXT("GASP (CMC + Mover)") : TEXT("GASP (CMC)"));
	}
	if (bHasAlsBpV1ToV4)
	{
		DetectedFamilies.Add(TEXT("ALS-BP (V1-V4)"));
	}

	if (!DetectedFamilies.IsEmpty())
	{
		PrimaryArch = DetectedFamilies[0];
	}

	TArray<FString> L2, L3, L4, L5;
	L2.Add(TEXT("CMC"));
	if (!MoverModes.IsEmpty() || !MoverCharacters.IsEmpty() || MoverCompClass != nullptr)
	{
		L2.Add(TEXT("Mover 2.0"));
	}
	if (!Choosers.IsEmpty() && !Databases.IsEmpty())
	{
		L3.Add(TEXT("ChooserTable -> MotionMatching (PoseSearch)"));
	}
	if (ALSV4CharClass || ALSRCharClass || bHasAlsBpV1ToV4)
	{
		L3.Add(TEXT("StateMachine + BlendSpace"));
	}
	L4.Add(TEXT("FootIK / FootPlacement"));
	if (!Choosers.IsEmpty())
	{
		L4.Add(TEXT("OrientationWarping"));
		L4.Add(TEXT("OffsetRootBone"));
	}
	if (bHasOverlaySystem || ALSV4CharClass || ALSRCharClass || bHasGarMount || GARCharClass)
	{
		L4.Add(TEXT("ALS 6-Part LayerBlending + OverlayPoses + HandIK + AimOffset"));
	}
	if (!Choosers.IsEmpty())
	{
		L5.Add(TEXT("Traversal (Chooser + MotionWarping)"));
	}
	if (!MoverModes.IsEmpty() || GARCharClass != nullptr)
	{
		L5.Add(TEXT("Slide / Custom Mover Modes"));
	}
	if (ALSV4CharClass || ALSRCharClass || GARCharClass)
	{
		L5.Add(TEXT("Mantle + Roll + Ragdoll/GetUp"));
	}

	auto ToJsonArr = [](const TArray<FString>& Arr, int32 MaxItems = 80)
	{
		TArray<TSharedPtr<FJsonValue>> Out;
		for (int32 i = 0; i < Arr.Num() && i < MaxItems; ++i)
		{
			Out.Add(MakeShared<FJsonValueString>(Arr[i]));
		}
		return Out;
	};

	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("engine"), FString::Printf(TEXT("%d.%d.%d"), ENGINE_MAJOR_VERSION, ENGINE_MINOR_VERSION, ENGINE_PATCH_VERSION));
	Out->SetStringField(TEXT("project_name"), FApp::GetProjectName());
	Out->SetStringField(TEXT("primary_architecture"), PrimaryArch);
	Out->SetArrayField(TEXT("detected_families"), ToJsonArr(DetectedFamilies));

	TSharedRef<FJsonObject> NativeClasses = MakeShared<FJsonObject>();
	NativeClasses->SetBoolField(TEXT("ALSV4_CPP"), ALSV4CharClass != nullptr);
	NativeClasses->SetBoolField(TEXT("ALS_Refactored"), ALSRCharClass != nullptr || ALSRAnimClass != nullptr);
	NativeClasses->SetBoolField(TEXT("GASP_ALS_R"), GARCharClass != nullptr);
	NativeClasses->SetBoolField(TEXT("GASP_Refactored"), GASPRCharClass != nullptr);
	NativeClasses->SetBoolField(TEXT("Mover"), MoverCompClass != nullptr);
	NativeClasses->SetBoolField(TEXT("Chooser"), ChooserClass != nullptr);
	NativeClasses->SetBoolField(TEXT("PoseSearch"), PoseSearchDbClass != nullptr && PoseSearchSchemaClass != nullptr);
	NativeClasses->SetBoolField(TEXT("AnimBuildRuntime"), AnimBuildMMClass != nullptr);
	Out->SetObjectField(TEXT("native_modules_loaded"), NativeClasses);

	TSharedRef<FJsonObject> Layers = MakeShared<FJsonObject>();
	Layers->SetArrayField(TEXT("L2_movement"), ToJsonArr(L2));
	Layers->SetArrayField(TEXT("L3_selection"), ToJsonArr(L3));
	Layers->SetArrayField(TEXT("L4_postprocess"), ToJsonArr(L4));
	Layers->SetArrayField(TEXT("L5_actions"), ToJsonArr(L5));
	Out->SetObjectField(TEXT("seven_layer_summary"), Layers);

	TSharedRef<FJsonObject> Counts = MakeShared<FJsonObject>();
	Counts->SetNumberField(TEXT("characters"), Characters.Num());
	Counts->SetNumberField(TEXT("mover_characters"), MoverCharacters.Num());
	Counts->SetNumberField(TEXT("main_abps"), MainABPs.Num());
	Counts->SetNumberField(TEXT("layer_abps"), LayerABPs.Num());
	Counts->SetNumberField(TEXT("anim_layer_interfaces"), Interfaces.Num());
	Counts->SetNumberField(TEXT("choosers"), Choosers.Num());
	Counts->SetNumberField(TEXT("pose_search_schemas"), Schemas.Num());
	Counts->SetNumberField(TEXT("pose_search_databases"), Databases.Num());
	Counts->SetNumberField(TEXT("skeletons"), Skeletons.Num());
	Counts->SetNumberField(TEXT("user_defined_enums"), Enums.Num());
	Counts->SetNumberField(TEXT("mover_modes"), MoverModes.Num());
	Out->SetObjectField(TEXT("asset_counts"), Counts);

	TSharedRef<FJsonObject> EntryAssets = MakeShared<FJsonObject>();
	EntryAssets->SetArrayField(TEXT("characters"), ToJsonArr(Characters));
	EntryAssets->SetArrayField(TEXT("mover_characters"), ToJsonArr(MoverCharacters));
	EntryAssets->SetArrayField(TEXT("main_abps"), ToJsonArr(MainABPs));
	EntryAssets->SetArrayField(TEXT("layer_abps"), ToJsonArr(LayerABPs));
	EntryAssets->SetArrayField(TEXT("anim_layer_interfaces"), ToJsonArr(Interfaces));
	EntryAssets->SetArrayField(TEXT("choosers"), ToJsonArr(Choosers));
	EntryAssets->SetArrayField(TEXT("pose_search_schemas"), ToJsonArr(Schemas));
	EntryAssets->SetArrayField(TEXT("skeletons"), ToJsonArr(Skeletons));
	EntryAssets->SetArrayField(TEXT("user_defined_enums"), ToJsonArr(Enums));
	EntryAssets->SetArrayField(TEXT("mover_modes"), ToJsonArr(MoverModes));
	Out->SetObjectField(TEXT("entry_assets"), EntryAssets);

	return JsonToString(Out);
}

FString UAnimLocoAdapterLibrary::DumpEnumDisplayNamesToJson(const FString& EnumAssetOrClassPath)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	if (EnumAssetOrClassPath.IsEmpty())
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("Empty enum path"));
		return JsonToString(Out);
	}

	UEnum* Enum = FindObject<UEnum>(nullptr, *EnumAssetOrClassPath);
	if (!Enum)
	{
		Enum = LoadObject<UEnum>(nullptr, *NormalizeObjectPath(EnumAssetOrClassPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	}
	if (!Enum)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load UEnum at '%s'"), *EnumAssetOrClassPath));
		return JsonToString(Out);
	}

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("enum_path"), Enum->GetPathName());
	Out->SetStringField(TEXT("enum_name"), Enum->GetName());
	Out->SetBoolField(TEXT("is_user_defined"), Enum->IsA<UUserDefinedEnum>());

	TArray<TSharedPtr<FJsonValue>> Entries;
	TSharedRef<FJsonObject> InternalToDisplay = MakeShared<FJsonObject>();
	TSharedRef<FJsonObject> DisplayToInternal = MakeShared<FJsonObject>();

	const int32 NumEnums = FMath::Max(0, Enum->NumEnums() - 1);
	for (int32 i = 0; i < NumEnums; ++i)
	{
		const FString InternalName = Enum->GetNameStringByIndex(i);
		const int64 Value = Enum->GetValueByIndex(i);
		const FString DisplayName = Enum->GetDisplayNameTextByIndex(i).ToString();

		TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
		Entry->SetNumberField(TEXT("index"), i);
		Entry->SetNumberField(TEXT("value"), static_cast<double>(Value));
		Entry->SetStringField(TEXT("internal_name"), InternalName);
		Entry->SetStringField(TEXT("display_name"), DisplayName);
		Entries.Add(MakeShared<FJsonValueObject>(Entry));

		InternalToDisplay->SetStringField(InternalName, DisplayName);
		DisplayToInternal->SetStringField(DisplayName, InternalName);
	}

	Out->SetArrayField(TEXT("entries"), Entries);
	Out->SetObjectField(TEXT("internal_to_display"), InternalToDisplay);
	Out->SetObjectField(TEXT("display_to_internal"), DisplayToInternal);
	return JsonToString(Out);
}

FString UAnimLocoAdapterLibrary::InspectCharacterMovementToJson(const FString& CharacterBlueprintPath)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	if (CharacterBlueprintPath.IsEmpty())
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), TEXT("Empty character blueprint path"));
		return JsonToString(Out);
	}

	UObject* Loaded = LoadObject<UObject>(nullptr, *NormalizeObjectPath(CharacterBlueprintPath), nullptr, LOAD_NoWarn | LOAD_Quiet);
	UBlueprint* BP = Cast<UBlueprint>(Loaded);
	UClass* TargetClass = BP ? BP->GeneratedClass.Get() : Cast<UClass>(Loaded);
	if (!TargetClass)
	{
		Out->SetBoolField(TEXT("ok"), false);
		Out->SetStringField(TEXT("error"), FString::Printf(TEXT("Could not load Blueprint or UClass from '%s'"), *CharacterBlueprintPath));
		return JsonToString(Out);
	}

	UClass* MoverCompBaseClass = FindObject<UClass>(nullptr, TEXT("/Script/Mover.MoverComponent"));
	UObject* CDO = TargetClass->GetDefaultObject();
	Out->SetBoolField(TEXT("ok"), true);
	Out->SetStringField(TEXT("asset"), CharacterBlueprintPath);
	Out->SetStringField(TEXT("generated_class"), TargetClass->GetPathName());
	Out->SetStringField(TEXT("parent_class"), TargetClass->GetSuperClass() ? TargetClass->GetSuperClass()->GetPathName() : TEXT("None"));

	TSharedRef<FJsonObject> CdoProps = MakeShared<FJsonObject>();
	ReadReflectedProperties(TargetClass, CDO, CdoProps, {
		TEXT("bUseControllerRotationPitch"),
		TEXT("bUseControllerRotationYaw"),
		TEXT("bUseControllerRotationRoll"),
		TEXT("Gait"),
		TEXT("DesiredGait"),
		TEXT("RotationMode"),
		TEXT("DesiredRotationMode"),
		TEXT("MovementMode"),
		TEXT("MovementState"),
		TEXT("Stance"),
		TEXT("DesiredStance"),
		TEXT("OverlayState"),
		TEXT("OverlayMode"),
		TEXT("DesiredOverlayMode"),
		TEXT("WalkSpeeds"),
		TEXT("RunSpeeds"),
		TEXT("SprintSpeeds"),
		TEXT("CrouchSpeeds")
	});
	Out->SetObjectField(TEXT("character_cdo"), CdoProps);

	bool bHasCmc = false;
	bool bHasMover = false;
	TSharedPtr<FJsonObject> MoverDetailsJson;

	if (ACharacter* CharCDO = Cast<ACharacter>(CDO))
	{
		if (UCharacterMovementComponent* CMC = CharCDO->GetCharacterMovement())
		{
			bHasCmc = true;
			TSharedRef<FJsonObject> CmcJson = MakeShared<FJsonObject>();
			ReadReflectedProperties(CMC->GetClass(), CMC, CmcJson, {
				TEXT("MaxWalkSpeed"),
				TEXT("MaxWalkSpeedCrouched"),
				TEXT("MaxAcceleration"),
				TEXT("BrakingDecelerationWalking"),
				TEXT("BrakingFriction"),
				TEXT("BrakingFrictionFactor"),
				TEXT("bUseSeparateBrakingFriction"),
				TEXT("GroundFriction"),
				TEXT("JumpZVelocity"),
				TEXT("AirControl"),
				TEXT("GravityScale"),
				TEXT("bOrientRotationToMovement"),
				TEXT("bUseControllerDesiredRotation"),
				TEXT("RotationRate"),
				TEXT("bAllowPhysicsRotationDuringAnimRootMotion")
			});
			Out->SetObjectField(TEXT("cmc"), CmcJson);
			Out->SetObjectField(TEXT("cmc_properties"), CmcJson);
		}
		if (USkeletalMeshComponent* Mesh = CharCDO->GetMesh())
		{
			TSharedRef<FJsonObject> MeshJson = MakeShared<FJsonObject>();
			MeshJson->SetStringField(TEXT("skeletal_mesh"), Mesh->GetSkeletalMeshAsset() ? Mesh->GetSkeletalMeshAsset()->GetPathName() : TEXT("None"));
			MeshJson->SetStringField(TEXT("anim_class"), Mesh->AnimClass ? Mesh->AnimClass->GetPathName() : TEXT("None"));
			Out->SetObjectField(TEXT("mesh"), MeshJson);
		}
	}

	TArray<TSharedPtr<FJsonValue>> ComponentsJson;
	FString OwnershipType = bHasCmc ? TEXT("CMC") : TEXT("Unknown");

	auto DescribeComponent = [&](UObject* CompTemplate, const FString& VarName, const FString& Source)
	{
		if (!CompTemplate)
		{
			return;
		}
		UClass* CompClass = CompTemplate->GetClass();
		const FString ClassName = CompClass->GetName();
		const bool bIsMover = (MoverCompBaseClass && CompClass->IsChildOf(MoverCompBaseClass)) || ClassName.Contains(TEXT("MoverComponent"));
		if (bIsMover)
		{
			bHasMover = true;
			OwnershipType = TEXT("Mover");
			MoverDetailsJson = InspectMoverComponentObject(CompTemplate);
		}

		// Also capture SkeletalMeshComponent on non-ACharacter Mover Pawns!
		if (USkeletalMeshComponent* SkelComp = Cast<USkeletalMeshComponent>(CompTemplate))
		{
			if (!Out->HasField(TEXT("mesh")) && (SkelComp->GetSkeletalMeshAsset() || SkelComp->AnimClass))
			{
				TSharedRef<FJsonObject> MeshJson = MakeShared<FJsonObject>();
				MeshJson->SetStringField(TEXT("component"), VarName);
				MeshJson->SetStringField(TEXT("skeletal_mesh"), SkelComp->GetSkeletalMeshAsset() ? SkelComp->GetSkeletalMeshAsset()->GetPathName() : TEXT("None"));
				MeshJson->SetStringField(TEXT("anim_class"), SkelComp->AnimClass ? SkelComp->AnimClass->GetPathName() : TEXT("None"));
				Out->SetObjectField(TEXT("mesh"), MeshJson);
			}
		}

		TSharedRef<FJsonObject> CompObj = MakeShared<FJsonObject>();
		CompObj->SetStringField(TEXT("name"), VarName);
		CompObj->SetStringField(TEXT("class"), CompClass->GetPathName());
		CompObj->SetStringField(TEXT("source"), Source);

		if (bIsMover || ClassName.Contains(TEXT("Mover")) || ClassName.Contains(TEXT("Action")) ||
			ClassName.Contains(TEXT("Slide")) || ClassName.Contains(TEXT("Traversal")) ||
			ClassName.Contains(TEXT("Trajectory")) || ClassName.Contains(TEXT("Overlay")))
		{
			CompObj->SetObjectField(TEXT("properties"), ExportNonDefaultObjectProperties(CompTemplate, 1000));
		}
		ComponentsJson.Add(MakeShared<FJsonValueObject>(CompObj));
	};

	TArray<UObject*> DefaultSubobjects;
	CDO->GetDefaultSubobjects(DefaultSubobjects);
	for (UObject* Sub : DefaultSubobjects)
	{
		if (Sub && Sub->IsA<UActorComponent>())
		{
			DescribeComponent(Sub, Sub->GetName(), TEXT("NativeDefaultSubobject"));
		}
	}

	UClass* WalkClass = TargetClass;
	while (WalkClass)
	{
		if (UBlueprint* ClassBP = Cast<UBlueprint>(WalkClass->ClassGeneratedBy))
		{
			if (ClassBP->SimpleConstructionScript)
			{
				for (USCS_Node* Node : ClassBP->SimpleConstructionScript->GetAllNodes())
				{
					if (Node && Node->ComponentTemplate)
					{
						DescribeComponent(Node->ComponentTemplate, Node->GetVariableName().ToString(), ClassBP->GetName());
					}
				}
			}
		}
		WalkClass = WalkClass->GetSuperClass();
	}

	Out->SetBoolField(TEXT("has_cmc"), bHasCmc);
	Out->SetBoolField(TEXT("has_mover"), bHasMover);
	Out->SetStringField(TEXT("displacement_owner"), OwnershipType);
	if (MoverDetailsJson.IsValid())
	{
		Out->SetObjectField(TEXT("mover"), MoverDetailsJson);
	}
	Out->SetArrayField(TEXT("components"), ComponentsJson);
	return JsonToString(Out);
}

FString UAnimLocoAdapterLibrary::InspectMoverAssetsToJson(const TArray<FString>& ContentRoots)
{
	TSharedRef<FJsonObject> Out = MakeShared<FJsonObject>();
	UClass* ModeBaseClass = FindObject<UClass>(nullptr, TEXT("/Script/Mover.BaseMovementMode"));
	UClass* TransBaseClass = FindObject<UClass>(nullptr, TEXT("/Script/Mover.BaseMovementModeTransition"));
	UClass* MoverCompClass = FindObject<UClass>(nullptr, TEXT("/Script/Mover.MoverComponent"));

	Out->SetBoolField(TEXT("ok"), true);
	Out->SetBoolField(TEXT("mover_plugin_loaded"), ModeBaseClass != nullptr || MoverCompClass != nullptr);

	// 1. Native C++ Mover classes (MovementModes, Transitions, MoverComponents)
	TArray<TSharedPtr<FJsonValue>> NativeModesJson;
	TArray<TSharedPtr<FJsonValue>> NativeTransitionsJson;
	TArray<TSharedPtr<FJsonValue>> NativeComponentsJson;
	for (TObjectIterator<UClass> It; It; ++It)
	{
		UClass* Cls = *It;
		if (!Cls || Cls->HasAnyClassFlags(CLASS_Abstract | CLASS_Deprecated | CLASS_NewerVersionExists) || Cls->ClassGeneratedBy != nullptr)
		{
			continue;
		}
		if (ModeBaseClass && Cls->IsChildOf(ModeBaseClass) && Cls != ModeBaseClass)
		{
			TSharedRef<FJsonObject> Item = MakeShared<FJsonObject>();
			Item->SetStringField(TEXT("class"), Cls->GetPathName());
			Item->SetObjectField(TEXT("cdo_defaults"), ExportNonDefaultObjectProperties(Cls->GetDefaultObject(), 600));
			NativeModesJson.Add(MakeShared<FJsonValueObject>(Item));
		}
		else if (TransBaseClass && Cls->IsChildOf(TransBaseClass) && Cls != TransBaseClass)
		{
			NativeTransitionsJson.Add(MakeShared<FJsonValueString>(Cls->GetPathName()));
		}
		else if (MoverCompClass && Cls->IsChildOf(MoverCompClass))
		{
			NativeComponentsJson.Add(MakeShared<FJsonValueString>(Cls->GetPathName()));
		}
	}

	// 2. Blueprint Mover Mode / Transition assets via AssetRegistry parent class + naming
	EnsureAssetRegistryReady();
	IAssetRegistry& AR = FModuleManager::LoadModuleChecked<FAssetRegistryModule>(TEXT("AssetRegistry")).Get();
	FARFilter Filter;
	Filter.bRecursivePaths = true;
	Filter.ClassPaths.Add(UBlueprint::StaticClass()->GetClassPathName());
	for (const FString& Root : ContentRoots)
	{
		if (Root.StartsWith(TEXT("/")))
		{
			Filter.PackagePaths.Add(FName(*Root));
		}
	}
	TArray<FAssetData> Assets;
	AR.GetAssets(Filter, Assets);

	TArray<TSharedPtr<FJsonValue>> BpModesJson;
	for (const FAssetData& AD : Assets)
	{
		const FString PkgName = AD.PackageName.ToString();
		if (PkgName.StartsWith(TEXT("/Engine/")))
		{
			continue;
		}
		FString NativeParent, ParentTag;
		AD.GetTagValue(TEXT("NativeParentClass"), NativeParent);
		AD.GetTagValue(TEXT("ParentClass"), ParentTag);
		const FString AssetName = AD.AssetName.ToString();
		const FString Combined = NativeParent + TEXT(" ") + ParentTag;

		const bool bIsMoverBp =
			Combined.Contains(TEXT("/Script/Mover.")) ||
			Combined.Contains(TEXT("MovementMode")) ||
			Combined.Contains(TEXT("MovementTransition")) ||
			AssetName.Contains(TEXT("MovementMode")) ||
			AssetName.Contains(TEXT("MovementTransition"));

		if (!bIsMoverBp)
		{
			continue;
		}

		TSharedRef<FJsonObject> BpObj = MakeShared<FJsonObject>();
		BpObj->SetStringField(TEXT("asset"), PkgName);
		BpObj->SetStringField(TEXT("parent_class"), !ParentTag.IsEmpty() ? ParentTag : NativeParent);
		if (UBlueprint* BP = Cast<UBlueprint>(AD.GetAsset()))
		{
			if (BP->GeneratedClass)
			{
				BpObj->SetObjectField(TEXT("cdo_properties"), ExportNonDefaultObjectProperties(BP->GeneratedClass->GetDefaultObject(), 800));
			}
		}
		BpModesJson.Add(MakeShared<FJsonValueObject>(BpObj));
	}

	Out->SetNumberField(TEXT("blueprint_mover_asset_count"), BpModesJson.Num());
	Out->SetNumberField(TEXT("blueprint_mode_count"), BpModesJson.Num());
	Out->SetArrayField(TEXT("blueprint_mover_assets"), BpModesJson);
	Out->SetNumberField(TEXT("native_mode_class_count"), NativeModesJson.Num());
	Out->SetNumberField(TEXT("native_mode_count"), NativeModesJson.Num());
	Out->SetArrayField(TEXT("native_mode_classes"), NativeModesJson);
	Out->SetArrayField(TEXT("native_transition_classes"), NativeTransitionsJson);
	Out->SetArrayField(TEXT("native_mover_component_classes"), NativeComponentsJson);
	return JsonToString(Out);
}
